from __future__ import annotations

import argparse
import json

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
    p_mcp.add_argument("--deterministic-only", action="store_true", default=False)
    p_mcp.add_argument("--verifier-url", default=None, help="OpenAI-compatible llama-server URL for Layer 2.")
    p_mcp.add_argument("--verifier-gguf", default=None, help="Path to local GGUF model for llama-cli Layer 2.")

    p_snap = sub.add_parser("snapshot", help="Record baseline snapshot for a workspace.")
    p_snap.add_argument("--workspace", default=".")
    p_snap.add_argument("--test-cmd", required=True)
    p_snap.add_argument("--allow-test-edits", action="store_true", default=False)
    p_snap.add_argument("--max-attempts", type=int, default=3)

    p_ver = sub.add_parser("verify", help="Run tests and evaluate gate via Rattle/AnTT kernel.")
    p_ver.add_argument("--workspace", default=".")
    p_ver.add_argument("--claim", required=True)
    p_ver.add_argument("--test-cmd", default=None, help="Must match the snapshot command.")
    p_ver.add_argument("--strategy-changed", action="store_true", default=False)
    p_ver.add_argument("--deterministic-only", action="store_true", default=False)
    p_ver.add_argument("--verifier-url", default=None)
    p_ver.add_argument("--verifier-model", default="rattlebolt-verifier")
    p_ver.add_argument("--verifier-gguf", default=None)
    p_ver.add_argument("--require-native-kernel", action="store_true", default=False)

    p_st = sub.add_parser("status", help="Check live receipt validity against git tree hash.")
    p_st.add_argument("--workspace", default=".")

    p_hook = sub.add_parser("hook", help="Hard enforcement hooks (stop, pre-commit).")
    hsub = p_hook.add_subparsers(dest="hook_kind", required=True)
    for kind in ("stop", "pre-commit"):
        hp = hsub.add_parser(kind)
        hp.add_argument("--workspace", default=".")
        policy = hp.add_mutually_exclusive_group()
        policy.add_argument("--strict", action="store_true", default=True,
                            help="Require an active session (default).")
        policy.add_argument("--allow-no-session", dest="strict", action="store_false",
                            help="Allow this hook to pass when no session exists.")

    sub.add_parser("doctor", help="Check Rattle/AnTT native kernel availability.")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "mcp":
        det_only = args.deterministic_only or (not args.verifier_url and not args.verifier_gguf)
        return serve_stdio(
            deterministic_only=det_only,
            verifier_url=args.verifier_url,
            verifier_gguf=args.verifier_gguf,
        )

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
        det_only = args.deterministic_only or (not args.verifier_url and not args.verifier_gguf)
        try:
            res = gate_verify(
                claim=args.claim,
                workspace=args.workspace,
                test_cmd=args.test_cmd,
                strategy_changed=args.strategy_changed,
                deterministic_only=det_only,
                require_native_kernel=args.require_native_kernel,
                verifier_url=args.verifier_url,
                verifier_model=args.verifier_model,
                verifier_gguf=args.verifier_gguf,
            )
        except (ValueError, RuntimeError) as exc:
            print(json.dumps({"error": str(exc)}))
            return 2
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
