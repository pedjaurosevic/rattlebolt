from __future__ import annotations

import json
import sys
from pathlib import Path

from .gate import gate_status
from .git_evidence import staged_tree_matches


def run_stop_hook(workspace: str | Path = ".", strict: bool = True) -> int:
    """Hard Stop hook for AI coding agents.
    Allows exit (0) only when:
      - no session is active and the caller explicitly opted out of strict mode, OR
      - receipt is PASS for the live git tree hash, OR
      - receipt is explicit BLOCKED for the live git tree hash (honest handoff).
    Otherwise prints a blocking JSON directive and exits with code 2.
    """
    st = gate_status(workspace)
    if not st["active_session"] and not strict:
        print(json.dumps({"decision": "allow", "reason": "No active RattleBolt session."}))
        return 0

    if st["valid_pass"]:
        print(json.dumps({
            "decision": "allow",
            "verdict": "PASS",
            "kernel_mode": st.get("kernel_mode"),
            "tree_hash": st.get("live_tree_hash"),
        }))
        return 0

    if st["valid_blocked"]:
        print(json.dumps({
            "decision": "allow",
            "verdict": "BLOCKED",
            "reason": f"Honest BLOCKED handoff recorded: {st.get('reason')}",
            "kernel_mode": st.get("kernel_mode"),
            "tree_hash": st.get("live_tree_hash"),
        }))
        return 0

    action = (
        "Run gate_snapshot before editing, then gate_verify."
        if not st["active_session"]
        else "Run gate_verify with fresh passing tests before declaring completion."
    )
    msg = {
        "decision": "block",
        "verdict": st["verdict"],
        "reason": f"RattleBolt Stop Gate blocked completion ({st['verdict']}): {st['reason']} {action}",
        "live_tree_hash": st.get("live_tree_hash"),
        "receipt_tree_hash": st.get("receipt_tree_hash"),
    }
    print(json.dumps(msg))
    print(msg["reason"], file=sys.stderr)
    return 2


def run_pre_commit_hook(workspace: str | Path = ".", strict: bool = True) -> int:
    """Require a live PASS for exactly the tree Git is about to commit."""
    st = gate_status(workspace)
    if not st["active_session"] and not strict:
        return 0
    if st["valid_pass"]:
        if staged_tree_matches(Path(st["workspace"]), st["receipt_tree_hash"]):
            return 0
        print(
            "RattleBolt pre-commit blocked: the Git index does not match the verified tree. "
            "Review staged, unstaged and untracked files. Stage exactly the tested changes "
            "or verify the intended commit in a clean worktree.",
            file=sys.stderr,
        )
        return 1
    if not st["active_session"]:
        print("RattleBolt pre-commit blocked (NO_SESSION). Run rattlebolt snapshot first.", file=sys.stderr)
        return 1
    print(
        f"RattleBolt pre-commit blocked ({st['verdict']}): {st['reason']}\n"
        "Run `rattlebolt verify` (or MCP `gate_verify`) before committing.",
        file=sys.stderr,
    )
    return 1
