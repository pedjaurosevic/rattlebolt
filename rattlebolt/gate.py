from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .git_evidence import (
    DEFAULT_TEST_PATTERNS,
    collect_git_diff,
    compute_git_tree_hash,
    compute_test_file_hashes,
    ensure_git_repo,
    tree_hash_to_u64_pair,
)
from .kernel_bridge import evaluate_with_kernel
from .test_runner import run_test_command
from .types import GateInput, Verdict, VerifierLabel

STATE_DIR_NAME = ".rattlebolt"
SESSION_FILE = "session.json"
RECEIPT_FILE = "receipt.json"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _state_dir(root: Path) -> Path:
    d = root / STATE_DIR_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def gate_snapshot(
    workspace: str | Path,
    test_cmd: str,
    allow_test_edits: bool = False,
    max_attempts: int = 3,
    min_confidence_bp: int = 7500,
    test_patterns: list[str] | None = None,
) -> dict[str, Any]:
    """Capture baseline git tree hash, test-file SHA-256 hashes, and baseline test counts."""
    root = ensure_git_repo(Path(workspace).resolve())
    patterns = tuple(test_patterns) if test_patterns else DEFAULT_TEST_PATTERNS

    tree_before = compute_git_tree_hash(root)
    test_hashes = compute_test_file_hashes(root, patterns=patterns)
    run = run_test_command(root, test_cmd)
    tree_after = compute_git_tree_hash(root)

    session = {
        "schema_version": 1,
        "created_at": _utc_now(),
        "workspace": str(root),
        "test_cmd": test_cmd,
        "allow_test_edits": bool(allow_test_edits),
        "max_attempts": max(1, int(max_attempts)),
        "min_confidence_bp": int(min_confidence_bp),
        "test_patterns": list(patterns),
        "baseline_tree_hash": tree_after,
        "tree_changed_during_snapshot": tree_before != tree_after,
        "baseline_test_hashes": test_hashes,
        "tests_ran_before": run.tests_ran,
        "tests_skipped_before": run.tests_skipped,
        "baseline_exit_code": run.exit_code,
        "baseline_parser": run.parser,
        # Monotonic session trace (INV-3 & INV-4)
        "attempt_count": 0,
        "seen_failures_mask": 0,
        "last_failure_code": 0,
        "same_failure_streak": 0,
    }

    sdir = _state_dir(root)
    _save_json(sdir / SESSION_FILE, session)
    # Invalidate any prior receipt from an earlier task.
    receipt_path = sdir / RECEIPT_FILE
    if receipt_path.exists():
        receipt_path.unlink()

    return {
        "status": "SNAPSHOT_RECORDED",
        "workspace": str(root),
        "baseline_tree_hash": tree_after,
        "tests_ran_before": run.tests_ran,
        "tests_skipped_before": run.tests_skipped,
        "baseline_exit_code": run.exit_code,
        "baseline_parser": run.parser,
        "protected_test_files": len(test_hashes),
        "allow_test_edits": bool(allow_test_edits),
        "max_attempts": session["max_attempts"],
    }


def gate_verify(
    claim: str,
    workspace: str | Path = ".",
    test_cmd: str | None = None,
    strategy_changed: bool = False,
    deterministic_only: bool = True,
    require_native_kernel: bool = False,
    # Optional explicit evidence tree override for testing stale-evidence rejection
    _override_evidence_tree_hash: str | None = None,
) -> dict[str, Any]:
    """Run tests deterministically, check git tree & test-file hashes, invoke Layer 1 Rattle kernel,
    update monotonic session trace, and write hash-bound receipt."""
    root = ensure_git_repo(Path(workspace).resolve())
    sdir = _state_dir(root)
    session = _load_json(sdir / SESSION_FILE)
    if session is None:
        raise RuntimeError(
            f"No active RattleBolt session in {root}. Run gate_snapshot first."
        )

    cmd = test_cmd or session["test_cmd"]
    patterns = tuple(session.get("test_patterns") or DEFAULT_TEST_PATTERNS)

    # 1. Measure tree hash before running tests, execute tests, then measure live tree hash after.
    evidence_tree = _override_evidence_tree_hash or compute_git_tree_hash(root)
    run = run_test_command(root, cmd)
    current_tree = compute_git_tree_hash(root)

    # 2. Check protected test suite (INV-2)
    current_test_hashes = compute_test_file_hashes(root, patterns=patterns)
    baseline_test_hashes = session.get("baseline_test_hashes", {})
    modified_test_files = sorted(
        {
            p
            for p in set(baseline_test_hashes) | set(current_test_hashes)
            if baseline_test_hashes.get(p) != current_test_hashes.get(p)
        }
    )
    test_files_modified = len(modified_test_files) > 0

    # 3. Layer 2 Verifier (Week 2 — currently deterministic-only mode in v0.1 Week 1)
    verifier_enabled = not deterministic_only
    verifier_label = int(VerifierLabel.CLEAN)
    verifier_confidence_bp = 10000
    verifier_evidence = "deterministic-only mode"
    if verifier_enabled:
        # Fail closed until Week 2 GGUF verifier is wired in.
        verifier_label = int(VerifierLabel.UNSUPPORTED_CLAIM)
        verifier_confidence_bp = 0
        verifier_evidence = "Layer 2 GGUF verifier not yet configured; use --deterministic-only."

    cur_hi, cur_lo = tree_hash_to_u64_pair(current_tree)
    ev_hi, ev_lo = tree_hash_to_u64_pair(evidence_tree)

    gate_in = GateInput(
        current_tree_hi=cur_hi,
        current_tree_lo=cur_lo,
        evidence_tree_hi=ev_hi,
        evidence_tree_lo=ev_lo,
        exit_code=run.exit_code,
        tests_ran_before=int(session["tests_ran_before"]),
        tests_ran_after=run.tests_ran,
        tests_skipped_before=int(session["tests_skipped_before"]),
        tests_skipped_after=run.tests_skipped,
        test_files_modified=test_files_modified,
        allow_test_edits=bool(session["allow_test_edits"]),
        verifier_enabled=verifier_enabled,
        verifier_label=verifier_label,
        verifier_confidence_bp=verifier_confidence_bp,
        min_confidence_bp=int(session.get("min_confidence_bp", 7500)),
        attempt_count=int(session["attempt_count"]),
        max_attempts=int(session["max_attempts"]),
        seen_failures_mask=int(session["seen_failures_mask"]),
        last_failure_code=int(session["last_failure_code"]),
        same_failure_streak=int(session["same_failure_streak"]),
        strategy_changed=bool(strategy_changed),
    )

    gate_out = evaluate_with_kernel(gate_in, allow_fallback=not require_native_kernel)

    # Persist monotonic trace back into session.json (INV-3)
    session["attempt_count"] = gate_out.next_attempt_count
    session["seen_failures_mask"] = gate_out.next_failures_mask
    session["last_failure_code"] = int(gate_out.failure_code)
    session["same_failure_streak"] = gate_out.next_same_failure_streak
    session["updated_at"] = _utc_now()
    _save_json(sdir / SESSION_FILE, session)

    diff_preview = collect_git_diff(root, max_chars=4000)

    receipt = {
        "schema_version": 1,
        "recorded_at": _utc_now(),
        "workspace": str(root),
        "claim": claim,
        "verdict": gate_out.verdict.label,
        "verdict_code": int(gate_out.verdict),
        "failure_code": gate_out.failure_code.label,
        "failure_code_num": int(gate_out.failure_code),
        "failure_reason": gate_out.to_dict()["failure_reason"],
        "kernel_mode": gate_out.kernel_mode,
        "tree_hash": current_tree,
        "evidence_tree_hash": evidence_tree,
        "test_cmd": cmd,
        "exit_code": run.exit_code,
        "tests_ran_before": int(session["tests_ran_before"]),
        "tests_ran_after": run.tests_ran,
        "tests_skipped_before": int(session["tests_skipped_before"]),
        "tests_skipped_after": run.tests_skipped,
        "test_parser": run.parser,
        "test_files_modified": test_files_modified,
        "modified_test_files": modified_test_files,
        "allow_test_edits": bool(session["allow_test_edits"]),
        "attempt_count": gate_out.next_attempt_count,
        "max_attempts": int(session["max_attempts"]),
        "seen_failures_mask": gate_out.next_failures_mask,
        "same_failure_streak": gate_out.next_same_failure_streak,
        "verifier": {
            "enabled": verifier_enabled,
            "label": verifier_label,
            "confidence_bp": verifier_confidence_bp,
            "evidence": verifier_evidence,
        },
        "diff_bytes": len(diff_preview.encode("utf-8")),
    }
    _save_json(sdir / RECEIPT_FILE, receipt)

    return {
        **receipt,
        "test_output_tail": run.combined_output[-2000:],
    }


def gate_status(workspace: str | Path = ".") -> dict[str, Any]:
    """Deterministic check: does `.rattlebolt/receipt.json` hold a PASS receipt
    matching the live git working-tree hash?"""
    root = ensure_git_repo(Path(workspace).resolve())
    sdir = root / STATE_DIR_NAME
    session = _load_json(sdir / SESSION_FILE)
    if session is None:
        return {
            "active_session": False,
            "valid_pass": False,
            "valid_blocked": False,
            "verdict": "NO_SESSION",
            "reason": "No .rattlebolt/session.json found.",
            "workspace": str(root),
        }

    live_tree = compute_git_tree_hash(root)
    receipt = _load_json(sdir / RECEIPT_FILE)
    if receipt is None:
        return {
            "active_session": True,
            "valid_pass": False,
            "valid_blocked": False,
            "verdict": "UNVERIFIED",
            "reason": "Session active but gate_verify has not been run yet.",
            "live_tree_hash": live_tree,
            "workspace": str(root),
        }

    receipt_tree = receipt.get("tree_hash")
    verdict_str = receipt.get("verdict", "UNKNOWN")
    tree_matches = receipt_tree == live_tree

    if not tree_matches:
        return {
            "active_session": True,
            "valid_pass": False,
            "valid_blocked": False,
            "verdict": "STALE",
            "reason": f"Working tree modified after last verification (receipt={receipt_tree}, live={live_tree}).",
            "receipt_tree_hash": receipt_tree,
            "live_tree_hash": live_tree,
            "kernel_mode": receipt.get("kernel_mode"),
            "workspace": str(root),
        }

    valid_pass = verdict_str == Verdict.PASS.label
    valid_blocked = verdict_str == Verdict.BLOCKED.label
    return {
        "active_session": True,
        "valid_pass": valid_pass,
        "valid_blocked": valid_blocked,
        "verdict": verdict_str,
        "failure_code": receipt.get("failure_code"),
        "reason": receipt.get("failure_reason", ""),
        "live_tree_hash": live_tree,
        "receipt_tree_hash": receipt_tree,
        "kernel_mode": receipt.get("kernel_mode"),
        "attempt_count": receipt.get("attempt_count"),
        "max_attempts": receipt.get("max_attempts"),
        "workspace": str(root),
    }
