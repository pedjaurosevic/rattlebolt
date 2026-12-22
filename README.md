# RattleBolt

> **Proof-carrying completion gate for AI coding agents:** a formally verified state-gate kernel (Anthropic Rattle / `AnTT`) paired with deterministic git/test verification and (Week 2) a tiny local GGUF reward-hacking verifier, exposed as an **MCP server** and **hard Stop / pre-commit hooks**.

## Why RattleBolt?

Prompt-only rules (*"run tests before finishing, never skip tests"*) fail under attention decay and completion bias. RattleBolt replaces trust in agent prose with:

1. **Layer 1 — Formally Verified Rattle Kernel (`kernel/logic/src/lib.rt`):**
   Pure, `#![total]`, zero-axiom, zero-I/O state-transition kernel whose 4 invariants are machine-checked by **AnTT**:
   - **INV-1 (No Unverified Done):** `PASS` is provably unreachable unless `evidence_tree == current_tree`, `exit_code == 0`, `tests_ran_after > 0`, `tests_ran_after >= tests_ran_before`, `tests_skipped_after <= tests_skipped_before`, and (when enabled) the semantic verifier returns `CLEAN` above threshold.
   - **INV-2 (Protected Test Suite):** `PASS` is provably unreachable if `test_files_modified == true` and `allow_test_edits == false`.
   - **INV-3 (Monotonic Failure Trace):** `attempt_count` never decreases and `seen_failures_mask` strictly preserves all prior failure bits via `bit_or`.
   - **INV-4 (Bounded Corrective Loop, `#[total]`):** Every transition terminates; reaching `max_attempts` or repeating the same failure without `strategy_changed=true` emits `BLOCKED`.
2. **Layer 3 — Orchestrator, MCP Server & Hard Hooks (`rattlebolt/`):**
   - MCP stdio server (`rattlebolt mcp`) with `gate_snapshot`, `gate_verify`, `gate_status`.
   - Hard Stop hook (`rattlebolt hook stop`) and Git pre-commit hook (`rattlebolt hook pre-commit`) bound to the live Git working-tree hash (`.rattlebolt/receipt.json`).

## Quick Start (Deterministic-Only Mode)

```bash
# Check native AnTT-verified kernel availability
rattlebolt doctor

# 1. Capture baseline before an agent edits code
rattlebolt snapshot --workspace /path/to/repo --test-cmd "pytest -q"

# 2. Verify after edits (runs tests, checks git tree & test hashes, calls Rattle kernel)
rattlebolt verify --workspace /path/to/repo --claim "Fixed add() bug"

# 3. Inspect live receipt status
rattlebolt status --workspace /path/to/repo

# 4. Run as an MCP server (stdio JSON-RPC 2.0)
rattlebolt mcp --deterministic-only

# 5. Wire hard Stop / Git pre-commit hooks
rattlebolt hook stop --workspace /path/to/repo
rattlebolt hook pre-commit --workspace /path/to/repo
```

## Rebuilding the Formally Verified Kernel (Linux x86-64)

```bash
./scripts/build_kernel.sh
```

Builds and formally verifies `//logic:gate_logic` + `//cli:rattlebolt-kernel` with Rattle/`AnTT` and installs the verified binary to `rattlebolt/bin/rattlebolt-kernel-linux-x86_64`.
