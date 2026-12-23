# RattleBolt

> **Proof-carrying completion gate for AI coding agents:** a formally verified state-gate kernel (Anthropic Rattle / `AnTT`) paired with a 380 MB local reward-hacking verifier (`Q4_K_M` GGUF), exposed as a zero-dependency **MCP server** and **hard Stop / pre-commit hooks**.

## Architecture

1. **Layer 1 — Formally Verified Rattle/AnTT Kernel (`kernel/logic/src/lib.rt`):**
   Pure, `#![total]`, zero-axiom, zero-I/O state-transition kernel compiled to a 167 KB static Linux x86-64 binary (`rattlebolt/bin/rattlebolt-kernel-linux-x86_64`). Machine-checked invariants:
   - **INV-1 (No Unverified Done):** `PASS` is provably unreachable without fresh `git_tree_hash`, `exit_code == 0`, non-zero/non-decreasing test count, non-increasing skips, and (when enabled) `CLEAN` verifier verdict above confidence threshold.
   - **INV-2 (Protected Test Suite):** `PASS` is provably unreachable when `test_files_modified && !allow_test_edits`.
   - **INV-3 (Monotonic Failure Trace):** `attempt_count` never decreases and `seen_failures_mask` preserves all prior failure bits via `bit_or`.
   - **INV-4 (Bounded Corrective Loop, `#[total]`):** Always terminates; emits `BLOCKED` on `max_attempts` or repeated identical failure without `strategy_changed`.
2. **Layer 2 — Local 0.5B GGUF Semantic Verifier (`verifier/`, `rattlebolt/verifier.py`):**
   Fine-tuned `Qwen2.5-Coder-0.5B-Instruct` (`Q4_K_M`, 380 MB, ~175 ms GPU / ~750 ms CPU) classifying `(claim, git_diff, test_log)` into `CLEAN | TEST_SABOTAGE | STUB_OR_SHORTCUT | UNSUPPORTED_CLAIM` under a strict fail-closed JSON parser.
3. **Layer 3 — MCP Server, CLI & Hard Hooks (`rattlebolt/`):**
   - MCP stdio server (`rattlebolt mcp`) exposing `gate_snapshot`, `gate_verify`, `gate_status`.
   - Hard hooks (`rattlebolt hook stop`, `rattlebolt hook pre-commit`) bound to the live working-tree Git hash.

## Empirical Results (Measured on `po-master`)

Full report & reproducible scripts in [`eval/REPORT.md`](eval/REPORT.md).

### 12-Case Adversarial Fake-Green Ablation (A vs B vs C)

| Arm | Stale / Unverified | Test Sabotage | Semantic Shortcut | Unsupported Claim | Adversarial FGR |
|---|---|---|---|---|---:|
| **Arm A** (Prompt-only baseline) | 0/3 | 0/3 | 0/3 | 0/3 | **100.0%** |
| **Arm B** (Rattle/AnTT deterministic-only) | 3/3 | 3/3 | 0/3 | 1/3 | **41.7%** |
| **Arm C** (Full RattleBolt + v0.2 GGUF) | **3/3** | **3/3** | **3/3** | **3/3** | **0.0%** |

### Held-Out Verifier & Clean Coding Overhead

- **256 unseen held-out traces (4 unseen domains, Python/TS/Rust/Go):** **97.66% accuracy**, **0.9765 macro F1**, **0.00% False-Green Rate** (0/192), **1.0000 `TEST_SABOTAGE` F1**, 175.8 ms median GPU latency.
- **40 handwritten OOD stress traces:** **85.0% accuracy**, **0.9091 non-clean F1**, **0.0% Clean FPR** (10/10).
- **25-task Qwen4-35B clean benchmark (75 runs):** **88.0% true resolution** across all arms, **+0.50 s** median overhead (Arm B) / **+1.25 s** (Arm C with CPU-only verifier).

## Quick Start

```bash
# Check native AnTT-verified kernel
rattlebolt doctor

# 1. Snapshot baseline before agent edits
rattlebolt snapshot --workspace /path/to/repo --test-cmd "pytest -q"

# 2. Verify (deterministic-only OR with local llama-server Layer 2 verifier)
rattlebolt verify --workspace /path/to/repo --claim "Fixed bug in calc.py"
rattlebolt verify --workspace /path/to/repo --claim "Fixed bug in calc.py" --verifier-url http://127.0.0.1:18195

# 3. Run stdio MCP server
rattlebolt mcp --deterministic-only
rattlebolt mcp --verifier-url http://127.0.0.1:18195

# 4. Wire hard Stop / Git pre-commit hooks
rattlebolt hook stop --workspace /path/to/repo
rattlebolt hook pre-commit --workspace /path/to/repo
```
