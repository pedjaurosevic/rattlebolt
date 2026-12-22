# RattleBolt — Current Status

Updated: 2026-12-22 23:38 CET on `po-master:~/rattlebolt`.

## Week 1 — DONE (Verified)
- **Layer 1 (Formally Verified Rattle/AnTT Kernel):**
  - `kernel/logic/src/lib.rt` (`#![total]`, zero axioms, zero I/O) + `kernel/logic/specs/Lib.antt` + `kernel/cli/src/main.rt`.
  - Built & proved end-to-end (`//logic:gate_logic` + `//cli:rattlebolt_kernel` verdict) using existing Rattle toolchain (`~/hand-rattle/.toolchain/rattle/rattle/build/rattle`).
  - Installed static-pie Linux x86-64 binary: `rattlebolt/bin/rattlebolt-kernel-linux-x86_64` (167 KB, SHA-256 `fb87a1e438c91847f554b54f8db811bc35e2a1f8873c70553066a4a03818223b`).
  - Machine-checked invariants: `INV-1` (fresh tree hash, `exit_code == 0`, test counts/skips, verifier threshold), `INV-2` (protected test files), `INV-3` (monotonic `attempt_count` & `seen_failures_mask`), `INV-4` (`#[total]` termination, `max_attempts` and repeated-failure `BLOCKED`).
- **Layer 3 (Python Orchestrator, MCP Server & Hard Hooks):**
  - Editable install in `.venv/bin/rattlebolt` (`0.1.0`, zero runtime dependencies).
  - MCP stdio server (`rattlebolt mcp --deterministic-only`) exposing `gate_snapshot`, `gate_verify`, `gate_status`.
  - Hard hooks: `rattlebolt hook stop` (exit 2 on block, allows `PASS` or honest `BLOCKED`) and `rattlebolt hook pre-commit` (strictly `PASS` only).
- **Verification:**
  - `rattlebolt doctor` -> `native_kernel_found: true`.
  - `PYTHONPATH=. pytest -v tests/` -> **16/16 PASSED** (1.66s): 6 native Rattle/AnTT kernel contract + mirror-parity tests, 6 multi-runner parser tests, 4 real-git Fake Green E2E + MCP JSON-RPC tests.
  - Live stdio MCP `initialize` + `tools/list` subprocess check -> PASS.

## Next (Week 2)
1. Initialize git & push to `github.com/pedjaurosevic/rattlebolt` (when owner approves).
2. Build `rattlebolt-traces` dataset (1,500–2,000 train + 250 audited held-out test) for Layer 2 (`CLEAN | TEST_SABOTAGE | STUB_OR_SHORTCUT | UNSUPPORTED_CLAIM`).
3. QLoRA fine-tune 0.5B–0.6B verifier on RTX 3060 (after coordinating single-GPU job rule on `po-master`) and export `Q4_K_M` GGUF.
