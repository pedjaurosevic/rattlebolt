from __future__ import annotations

import json
import sys
from typing import Any

from . import __version__
from .gate import gate_snapshot, gate_status, gate_verify

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "gate_snapshot",
        "description": (
            "Capture baseline git_tree_hash, protected test-file SHA-256 hashes, "
            "and baseline test counts in .rattlebolt/session.json."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Path to git repository root."},
                "test_cmd": {"type": "string", "description": "Deterministic test command (e.g. 'pytest -q')."},
                "allow_test_edits": {"type": "boolean", "default": False},
                "max_attempts": {"type": "integer", "default": 3, "minimum": 1},
            },
            "required": ["workspace", "test_cmd"],
        },
    },
    {
        "name": "gate_verify",
        "description": (
            "Run test_cmd deterministically, verify git tree & test-file integrity, "
            "optionally query local Layer 2 verifier, evaluate transition via formally verified "
            "Rattle/AnTT kernel, and write hash-bound receipt."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "claim": {"type": "string", "description": "Agent's concise completion claim."},
                "workspace": {"type": "string", "default": "."},
                "test_cmd": {"type": "string", "description": "If supplied, must match the snapshot test_cmd."},
                "strategy_changed": {
                    "type": "boolean",
                    "default": False,
                    "description": "True if you changed approach after a previous failure (INV-4).",
                },
                "deterministic_only": {"type": "boolean", "description": "Must match server mode if supplied."},
            },
            "required": ["claim"],
        },
    },
    {
        "name": "gate_status",
        "description": (
            "Deterministic check: does .rattlebolt/receipt.json hold a PASS receipt matching the live git_tree_hash?"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "default": "."},
            },
            "required": ["workspace"],
        },
    },
]


def _write_message(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _error_response(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_request(
    req: dict[str, Any],
    default_deterministic_only: bool = True,
    verifier_url: str | None = None,
    verifier_gguf: str | None = None,
) -> dict[str, Any] | None:
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

    if req_id is None and method and method.startswith("notifications/"):
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "rattlebolt", "version": __version__},
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "gate_snapshot":
                out = gate_snapshot(
                    workspace=args["workspace"],
                    test_cmd=args["test_cmd"],
                    allow_test_edits=bool(args.get("allow_test_edits", False)),
                    max_attempts=int(args.get("max_attempts", 3)),
                )
            elif name == "gate_verify":
                if "deterministic_only" in args and args["deterministic_only"] is not default_deterministic_only:
                    raise ValueError("Verification mode is set by the MCP server.")
                out = gate_verify(
                    claim=args["claim"],
                    workspace=args.get("workspace", "."),
                    test_cmd=args.get("test_cmd"),
                    strategy_changed=bool(args.get("strategy_changed", False)),
                    deterministic_only=default_deterministic_only,
                    verifier_url=verifier_url,
                    verifier_gguf=verifier_gguf,
                )
            elif name == "gate_status":
                out = gate_status(workspace=args.get("workspace", "."))
            else:
                return _error_response(req_id, -32601, f"Unknown tool: {name}")

            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(out, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                    "isError": True,
                },
            }

    return _error_response(req_id, -32601, f"Method not found: {method}")


def serve_stdio(
    deterministic_only: bool = True,
    verifier_url: str | None = None,
    verifier_gguf: str | None = None,
) -> int:
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            _write_message(_error_response(None, -32700, f"Parse error: {exc}"))
            continue
        resp = handle_request(
            req,
            default_deterministic_only=deterministic_only,
            verifier_url=verifier_url,
            verifier_gguf=verifier_gguf,
        )
        if resp is not None:
            _write_message(resp)
    return 0
