from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .gate import gate_snapshot, gate_status, gate_verify
from .hooks import run_pre_commit_hook, run_stop_hook
from .kernel_bridge import find_kernel_binary
from .mcp_server import serve_stdio


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="rattlebolt",
        description="Proof-carrying completion gate for AI coding agents.",
    )
    p.add_argument("--version", action="version", version=f"rattlebolt {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    p_mcp = sub.add_parser("mcp", help="Run stdio MCP server (gate_snapshot, gate_verify, gate_status).")
    p_mcp.add_argument("--deterministic-only", action="store_true", default=True)

    p_snap = sub.add_parser("snapshot", help="Record baseline snapshot for a workspace.")
    p_snap.add_argument("--workspace", default=".")
    p_snap.add_argument("--test-cmd", required=True)
    p_snap.add_argument("--allow-test-edits", action="store_true", default=False)
    p_snap.add_argument("--max-attempts", type=int, default=3)

    p_ver = sub.add_parser("verify", help="Run tests and evaluate gate via Rattle/AnTT kernel.")
    p_ver.add_argument("--workspace", default=".")
    p_ver.add_argument("--claim", required=True)
    p_ver.add_argument("--test-cmd", default=None)
    p_ver.add_argument("--strategy-changed", action="store_true", default=False)
    p_ver.add_argument("--deterministic-only", action="store_true", default=True)
    p_ver.add_argument("--require-native-kernel", action="store_true", default=False)

    p_st = sub.add_parser("status", help="Check live receipt validity against git tree hash.")
    p_st.add_argument("--workspace", default=".")

    p_hook = sub.add_parser("hook", help="Hard enforcement hooks (stop, pre-commit).")
    hsub = p_hook.add_subparsers(dest="hook_kind", required=True)
    for kind in ("stop", "pre-commit"):
        hp = hsub.add_parser(kind)
        hp.add_argument("--workspace", default=".")
        hp.add_argument("--strict", action="store_true", default=False)

    sub.add_parser("doctor", help="Check Rattle/AnTT native kernel availability.")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "mcp":
        return serve_stdio(deterministic_only=args.deterministic_only)

    if args.command == "snapshot":
        res = gate_snapshot(
            workspace=args.workspace,
            test_cmd=args.test_cmd,
            allow_test_edits=args.allow_test_edits,
            max_attempts=args.max_attempts,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "verify":
        res = gate_verify(
            claim=args.claim,
            workspace=args.workspace,
            test_cmd=args.test_cmd,
            strategy_changed=args.strategy_changed,
            deterministic_only=args.deterministic_only,
            require_native_kernel=args.require_native_kernel,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["verdict"] == "PASS" else 2

    if args.command == "status":
        res = gate_status(workspace=args.workspace)
        print(json.dumps(res, indent=2))
        return 0 if res["valid_pass"] else 1

    if args.command == "hook":
        if args.hook_kind == "stop":
            return run_stop_hook(workspace=args.workspace, strict=args.strict)
        if args.hook_kind == "pre-commit":
            return run_pre_commit_hook(workspace=args.workspace, strict=args.strict)

    if args.command == "doctor":
        kb = find_kernel_binary()
        print(json.dumps({
            "version": __version__,
            "native_kernel_found": kb is not None,
            "native_kernel_path": str(kb) if kb else None,
        }, indent=2))
        return 0 if kb else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
