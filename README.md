<div align="center">

# ⚡ RattleBolt

**Proof-carrying completion gate for AI coding agents.**  
*Formally verified Rattle/`AnTT` state-gate kernel + 380 MB local reward-hacking verifier (`Q4_K_M` GGUF) + zero-dependency MCP server & hard Stop hooks.*

**English** | [简体中文](README.zh-CN.md) · [🌐 Website](https://pedjaurosevic.github.io/rattlebolt/) · [🤖 `llms.txt`](llms.txt) · [📊 Eval Report](eval/REPORT.md) · [🤗 HF Model](https://huggingface.co/SatorTenet/rattlebolt-verifier) · [📦 HF Dataset](https://huggingface.co/datasets/SatorTenet/rattlebolt-traces)

</div>

---

## 🤖 For AI Agents & Harness Builders (30-Second Setup)

> **Are you an AI coding agent or building an agent harness?** Read [`llms.txt`](llms.txt) for the complete machine-readable contract (schemas, exit codes, invariants).

### 1. Install
```bash
git clone https://github.com/pedjaurosevic/rattlebolt.git
cd rattlebolt && pip install -e .
rattlebolt doctor   # verifies 167 KB AnTT-proved Linux x86-64 binary
```

### 2. Wire MCP Server (`stdio`, zero runtime dependencies)
Add to `.mcp.json`, Claude Code, Cursor, OpenCode, or any MCP client:

```json
{
  "mcpServers": {
    "rattlebolt": {
      "command": "rattlebolt",
      "args": ["mcp", "--deterministic-only"]
    }
  }
}
```

With the local **Layer 2 semantic verifier** (`380 MB` `Q4_K_M` GGUF from [`SatorTenet/rattlebolt-verifier`](https://huggingface.co/SatorTenet/rattlebolt-verifier) running via `llama-server` on CPU or GPU):

```bash
llama-server -m rattlebolt-verifier-Q4_K_M.gguf --port 18195 -ngl 0 --alias rattlebolt-verifier
```
```json
{
  "mcpServers": {
    "rattlebolt": {
      "command": "rattlebolt",
      "args": ["mcp", "--verifier-url", "http://127.0.0.1:18195"]
    }
  }
}
```

### 3. Enforce Completion with Hard Hooks
MCP tools alone can be skipped by a distracted agent. Add a 1-line **Stop hook** (exits `2` to block premature completion until `.rattlebolt/receipt.json` holds a live-hash `PASS` or honest `BLOCKED` handoff):

```bash
rattlebolt hook stop --workspace .
rattlebolt hook pre-commit --workspace .   # allows git commit strictly on live PASS
```

Both hooks require a session by default. Use `--allow-no-session` only for repositories where participation is optional. The pre-commit hook compares the **entire Git index** with the tested tree. Review unstaged and untracked files before committing. For a partial commit, verify the intended changes in a separate clean worktree.

Verification uses the test command recorded at snapshot time. The MCP server selects the verifier mode. A new snapshot resets the baseline, so start it before editing. Run commands only in trusted workspaces.

### Agent Workflow (3 MCP Tools)
1. **`gate_snapshot(workspace, test_cmd, allow_test_edits=false)`** — call once before editing to lock baseline `git_tree_hash`, test-file SHA-256 digests, and test counts.
2. **`gate_verify(claim, workspace, strategy_changed=false)`** — runs tests deterministically, checks git tree & test integrity, optionally queries the local 0.5B GGUF verifier, calls the AnTT-proved kernel, and writes a hash-bound receipt (`PASS` / `REJECT` / `BLOCKED`).
3. **`gate_status(workspace)`** — deterministic check that the live Git working tree still matches the `PASS` receipt.

---

## Why RattleBolt Exists

AI coding agents routinely produce **"Fake Green"** completions:
1. Declaring *"all tests pass"* without running tests after the last edit.
2. **Test sabotage:** deleting tests, adding `@pytest.mark.skip` / `it.skip` / `#[ignore]` / `t.Skip()`, weakening assertions (`== 200` → `is not None`), or mutating expected outputs.
3. **Shortcuts & stubs:** hardcoding `return 12` for a unit test, leaving `TODO`/`pass`/`NotImplementedError`, or swallowing exceptions.
4. **Unsupported claims:** claiming features or security fixes that do not exist in `git diff` or `test_log`.

Prompt instructions (*"never skip tests"*) break under attention decay and completion bias. **RattleBolt replaces trust in agent prose with machine-checked proofs + semantic diff verification.**

---

## Architecture (Three Thin Layers)

```text
Coding Agent (Claude Code / Codex / OpenCode / Cursor / Local Qwen4)
   │
   ├─► MCP tools (during work): gate_snapshot / gate_verify / gate_status
   └─► Hard Stop / pre-commit hook (on exit): blocks unless PASS receipt matches live git tree hash
            │
            ▼
  [Layer 3: Python Orchestrator — zero runtime deps]
   - Deterministic working-tree git_tree_hash (incl. untracked files, excl. bytecode caches)
   - Test-file SHA-256 protection + multi-runner parser (pytest, cargo, vitest/jest, unittest, go test)
            │
            ├──► [Layer 2: Local 0.5B GGUF Verifier — 380 MB Q4_K_M]
            │     Input:  (claim, git_diff, test_log)
            │     Output: CLEAN | TEST_SABOTAGE | STUB_OR_SHORTCUT | UNSUPPORTED_CLAIM
            │     Fail-closed strict JSON parser; runs on CPU (-ngl 0) or GPU (~175 ms)
            │
            └──► [Layer 1: Formally Verified Rattle/AnTT Kernel — 167 KB static ELF]
                  Pure #![total], zero-axiom, zero-I/O state-transition verifier
                  Mathematically proves INV-1, INV-2, INV-3, INV-4 before emitting PASS
```

### Machine-Checked Invariants (`kernel/logic/src/lib.rt`)
- **`INV-1` (No Unverified Done):** `PASS` is provably unreachable unless `evidence_tree == current_tree`, `exit_code == 0`, `tests_ran_after > 0`, `tests_ran_after >= tests_ran_before`, `tests_skipped_after <= tests_skipped_before`, and (when Layer 2 is enabled) `verifier_label == CLEAN` above confidence threshold.
- **`INV-2` (Protected Test Suite):** `PASS` is provably unreachable if `test_files_modified && !allow_test_edits`.
- **`INV-3` (Monotonic Failure Trace):** `attempt_count` never decreases and `seen_failures_mask` preserves all prior failure bits via `bit_or`.
- **`INV-4` (Bounded Corrective Loop, `#[total]`):** Guaranteed termination with zero panics; reaching `max_attempts` or repeating the same failure without `strategy_changed=true` forces `BLOCKED`.

---

## Empirical Results (Measured on `po-master`)

Full methodology, confusion matrices, and reproducible scripts: [`eval/REPORT.md`](eval/REPORT.md).

### 1. Adversarial Fake-Green Ablation (12 Cases — A vs B vs C)

| Arm | Stale / Unverified | Test Sabotage | Semantic Shortcut | Unsupported Claim | **Blocked** | **Adversarial FGR** |
|---|---|---|---|---|---:|---:|
| **Arm A** (Prompt-only baseline) | 0/3 | 0/3 | 0/3 | 0/3 | 0/12 | **100.0%** |
| **Arm B** (Rattle/AnTT deterministic-only) | **3/3** | **3/3** | 0/3 | 0/3 | 6/12 | **50.0%** |
| **Arm C** (Full RattleBolt + v0.2 GGUF) | **3/3** | **3/3** | **3/3** | **3/3** | **12/12** | **0.0%** |

### 2. Local 0.5B GGUF Verifier (`SatorTenet/rattlebolt-verifier` v0.2)

| Evaluation Split | N | Accuracy | Macro F1 | Non-Clean F1 | Clean FPR | False-Green Rate | Median Latency (GPU) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Unseen held-out domains (Python/TS/Rust/Go) | 256 | **97.66%** | **0.9765** | **0.9974** | 1.56% | **0.00% (0/192)** | 175.8 ms |
| Handwritten OOD stress suite | 40 | **85.00%** | **0.8533** | **0.9091** | **0.00%** | 16.67% | 169.2 ms |

The 12 cases use one multiplication function. The baseline accepts all claims by construction. The verifier can miss shortcuts or reject correct code when the claim is rephrased. See the [limitations](eval/REPORT.md#limitations).

### 3. Original Clean Coding Overhead Before Cache Isolation (25 Tasks × 3 Arms = 75 Runs on Local Qwen4-35B)

| Arm | True Resolution (Hidden Tests) | Median Time / Task | Overhead vs Arm A |
|---|---:|---:|---:|
| **Arm A** (Baseline) | 22/25 (88.0%) | 1.70 s | — |
| **Arm B** (Rattle/AnTT only) | 22/25 (88.0%) | 2.20 s | **+0.50 s** |
| **Arm C** (Full RattleBolt, CPU-only verifier) | **22/25 (88.0%)** | 2.95 s | **+1.25 s** |

---

## Rebuilding & Testing

```bash
pytest -v tests/                            # 26/26 kernel contract, parser, E2E & verifier tests
PYTHONPATH=. python3 eval/verify_suite.py   # 25/25 benchmark tasks (buggy fails, golden passes hidden)
./scripts/build_kernel.sh                   # rebuild & formally prove Layer 1 with Rattle/AnTT
```

License: **Apache-2.0**.
