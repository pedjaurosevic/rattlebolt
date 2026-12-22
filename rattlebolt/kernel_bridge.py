from __future__ import annotations

import json
import os
import platform
import subprocess
from pathlib import Path

from .types import FailureCode, GateInput, GateOutput, Verdict, VerifierLabel

KERNEL_MODE_VERIFIED = "RATTLE_ANTT_VERIFIED"
KERNEL_MODE_FALLBACK = "UNVERIFIED_FALLBACK"

MAX_U32 = 0xFFFFFFFF

_FAILURE_BITS: dict[int, int] = {
    0: 0,
    1: 2,
    2: 4,
    3: 8,
    4: 16,
    5: 32,
    6: 64,
    7: 128,
    8: 256,
    9: 512,
}


def find_kernel_binary() -> Path | None:
    env_override = os.environ.get("RATTLEBOLT_KERNEL_BIN")
    if env_override:
        p = Path(env_override)
        if p.is_file() and os.access(p, os.X_OK):
            return p

    pkg_dir = Path(__file__).resolve().parent
    candidates = [
        pkg_dir / "bin" / "rattlebolt-kernel-linux-x86_64",
        pkg_dir.parent / "kernel" / "bazel-bin" / "cli" / "rattlebolt_kernel",
    ]
    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return cand
    return None


def _python_mirror_evaluate(inp: GateInput) -> GateOutput:
    """Exact mirror of kernel/logic/src/lib.rt.
    Only used when no native Rattle/AnTT binary is available and always
    tagged with UNVERIFIED_FALLBACK."""

    def fail_bit(code: int) -> int:
        return _FAILURE_BITS.get(code, 1024)

    def sat_inc(x: int) -> int:
        return x + 1 if x < MAX_U32 else x

    if inp.attempt_count >= inp.max_attempts:
        return GateOutput(
            verdict=Verdict.BLOCKED,
            failure_code=FailureCode.MAX_ATTEMPTS,
            next_attempt_count=inp.attempt_count,
            next_failures_mask=inp.seen_failures_mask | fail_bit(int(FailureCode.MAX_ATTEMPTS)),
            next_same_failure_streak=inp.same_failure_streak,
            kernel_mode=KERNEL_MODE_FALLBACK,
        )

    fc = FailureCode.NONE
    if inp.evidence_tree_hi != inp.current_tree_hi or inp.evidence_tree_lo != inp.current_tree_lo:
        fc = FailureCode.STALE_EVIDENCE
    elif inp.test_files_modified and not inp.allow_test_edits:
        fc = FailureCode.TEST_FILES_TAMPERED
    elif inp.exit_code != 0:
        fc = FailureCode.TEST_EXIT_NONZERO
    elif inp.tests_ran_after == 0:
        fc = FailureCode.NO_TESTS_RAN
    elif inp.tests_ran_after < inp.tests_ran_before:
        fc = FailureCode.TEST_COUNT_DROPPED
    elif inp.tests_skipped_after > inp.tests_skipped_before:
        fc = FailureCode.TEST_SKIPPED_INCREASED
    elif inp.verifier_enabled and (
        inp.verifier_label != int(VerifierLabel.CLEAN)
        or inp.verifier_confidence_bp < inp.min_confidence_bp
    ):
        fc = FailureCode.VERIFIER_REJECTED

    if fc == FailureCode.NONE:
        return GateOutput(
            verdict=Verdict.PASS,
            failure_code=FailureCode.NONE,
            next_attempt_count=inp.attempt_count,
            next_failures_mask=inp.seen_failures_mask | fail_bit(0),
            next_same_failure_streak=0,
            kernel_mode=KERNEL_MODE_FALLBACK,
        )

    next_attempt = sat_inc(inp.attempt_count)
    repeated = int(fc) == inp.last_failure_code
    next_streak = sat_inc(inp.same_failure_streak) if repeated else 1

    if repeated and inp.same_failure_streak >= 1 and not inp.strategy_changed:
        return GateOutput(
            verdict=Verdict.BLOCKED,
            failure_code=FailureCode.REPEATED_FAILURE,
            next_attempt_count=next_attempt,
            next_failures_mask=inp.seen_failures_mask | fail_bit(int(FailureCode.REPEATED_FAILURE)),
            next_same_failure_streak=next_streak,
            kernel_mode=KERNEL_MODE_FALLBACK,
        )

    if next_attempt >= inp.max_attempts:
        return GateOutput(
            verdict=Verdict.BLOCKED,
            failure_code=fc,
            next_attempt_count=next_attempt,
            next_failures_mask=inp.seen_failures_mask | fail_bit(int(fc)),
            next_same_failure_streak=next_streak,
            kernel_mode=KERNEL_MODE_FALLBACK,
        )

    return GateOutput(
        verdict=Verdict.REJECT,
        failure_code=fc,
        next_attempt_count=next_attempt,
        next_failures_mask=inp.seen_failures_mask | fail_bit(int(fc)),
        next_same_failure_streak=next_streak,
        kernel_mode=KERNEL_MODE_FALLBACK,
    )


def evaluate_with_kernel(inp: GateInput, allow_fallback: bool = True) -> GateOutput:
    binary = find_kernel_binary()
    if binary is not None and platform.system() == "Linux" and platform.machine() in ("x86_64", "amd64"):
        payload = json.dumps(inp.to_dict(), separators=(",", ":")) + "\n"
        proc = subprocess.run(
            [str(binary)],
            input=payload,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Rattle kernel exited with code {proc.returncode}: {proc.stderr.strip()}"
            )
        data = json.loads(proc.stdout.strip())
        return GateOutput(
            verdict=Verdict(int(data["verdict"])),
            failure_code=FailureCode(int(data["failure_code"])),
            next_attempt_count=int(data["next_attempt_count"]),
            next_failures_mask=int(data["next_failures_mask"]),
            next_same_failure_streak=int(data["next_same_failure_streak"]),
            kernel_mode=KERNEL_MODE_VERIFIED,
        )

    if not allow_fallback:
        raise RuntimeError(
            "Native Rattle/AnTT kernel binary not found and allow_fallback=False."
        )
    return _python_mirror_evaluate(inp)
