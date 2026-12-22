from __future__ import annotations

import json
import sys
from pathlib import Path

from .gate import gate_status


def run_stop_hook(workspace: str | Path = ".", strict: bool = False) -> int:
    """Hard Stop hook for AI coding agents.
    Allows exit (0) only when:
      - no RattleBolt session is active (unless --strict), OR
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

    msg = {
        "decision": "block",
        "verdict": st["verdict"],
        "reason": (
            f"RattleBolt Stop Gate blocked completion ({st['verdict']}): {st['reason']} "
            "Run gate_verify with fresh passing tests before declaring completion."
        ),
        "live_tree_hash": st.get("live_tree_hash"),
        "receipt_tree_hash": st.get("receipt_tree_hash"),
    }
    print(json.dumps(msg))
    print(msg["reason"], file=sys.stderr)
    return 2


def run_pre_commit_hook(workspace: str | Path = ".", strict: bool = False) -> int:
    """Git pre-commit hook: blocks commit unless gate_status is strictly PASS for live tree."""
    st = gate_status(workspace)
    if not st["active_session"] and not strict:
        return 0
    if st["valid_pass"]:
        return 0
    print(
        f"RattleBolt pre-commit blocked ({st['verdict']}): {st['reason']}\n"
        "Run `rattlebolt verify` (or MCP `gate_verify`) before committing.",
        file=sys.stderr,
    )
    return 1
