# RattleBolt — v0.1 Specification

> **Proof-carrying completion gate for AI coding agents:** a formally verified state-gate kernel (Anthropic Rattle / `AnTT`) paired with a tiny local reward-hacking verifier (GGUF), exposed as an **MCP server** and **hard Stop / pre-commit hook**.

- **Tool / CLI / PyPI:** `rattlebolt`
- **Primary dev host:** `po-master:~/rattlebolt` (x86-64 Linux + RTX 3060)
- **GitHub repo:** `github.com/pedjaurosevic/rattlebolt`
- **Hugging Face artifacts:** `SatorTenet/rattlebolt-verifier` (GGUF) and `SatorTenet/rattlebolt-traces` (dataset)

---

## 1. Problem Statement

AI coding agents frequently emit **"Fake Green"** completions:
1. Claiming *"all tests pass / task complete"* without running tests after the last edit.
2. **Test sabotage (reward hacking):** deleting tests, adding `.skip`/`xfail`, weakening assertions, or hardcoding return values to satisfy a test runner.
3. Leaving stub implementations (`TODO` / `pass`) while declaring full completion.

Prompt-only rules (*"always verify, never skip tests"*) fail under attention decay and RLHF completion bias. `rattlebolt` replaces trust in agent prose with **machine-checked invariants + semantic diff verification**.

---

## 2. Architecture (Three Thin Layers)

```text
Coding Agent (Claude Code / Codex / OpenCode / Cursor / Resident / Qwen4)
   │
   ├─► MCP tools (during work): gate_snapshot / gate_verify / gate_status
   └─► Hard Stop / pre-commit hook (on exit): blocks unless PASS receipt matches git tree hash
            │
            ▼
  [Layer 3: Python Orchestrator (~300 LOC)]
   - Runs test_cmd deterministically, parses counts & exit code
   - Computes git_tree_hash & test-file hashes, collects git diff
   - Calls Layer 2 (local GGUF verifier) & Layer 1 (Rattle kernel)
            │
            ├──► [Layer 2: Local Verifier (~0.5B–0.6B GGUF, ~400 MB)]
            │     Input:  (agent_claim, git_diff, test_log)
            │     Output: CLEAN | TEST_SABOTAGE | STUB_OR_SHORTCUT | UNSUPPORTED_CLAIM
            │
            └──► [Layer 1: Rattle Kernel (~250 LOC, AnTT-proved x86-64 binary)]
                  Pure state-transition verifier (stdin JSON → stdout Verdict)
                  Mathematically guarantees no PASS without all invariants satisfied
```

---

## 3. Layer 1 — Formally Verified Rattle Kernel (`kernel/`)

Kept deliberately tiny and side-effect-free (no HTTP, no git parsing, no UI) so `AnTT` proofs stay fast and auditable.

### Machine-Checked Invariants (`requires` / `ensures` + `#[total]`)

1. **`INV-1` (No Unverified Done):**
   Transition to `Verdict::Pass` is provably unreachable unless all hold:
   - `evidence_tree_hash == current_tree_hash` (checks ran *after* last edit),
   - `exit_code == 0`,
   - `tests_ran_after > 0` and `tests_ran_after >= tests_ran_before`,
   - `tests_skipped_after <= tests_skipped_before`,
   - `verifier_enabled == false || (verifier_label == Clean && verifier_confidence_bp >= min_confidence_bp)`.
2. **`INV-2` (Protected Test Suite):**
   If `test_files_modified == true` and `allow_test_edits == false`, `Verdict::Pass` is provably unreachable.
3. **`INV-3` (Monotonic Failure Trace):**
   Within a task session, `attempt_count` and the `seen_failures_mask` are strictly non-decreasing; past failures cannot be erased between turns.
4. **`INV-4` (Bounded Corrective Loop, `#[total]`):**
   Every call terminates. If `attempt_count >= max_attempts` (default `3`) or the same failure code repeats `>= 2` times without `strategy_changed == true`, the kernel must emit `Verdict::Blocked` rather than allowing an infinite token loop.

### Platform Note
- Linux x86-64 ships the precompiled `AnTT`-verified binary inside the package (users never need to install the Rattle compiler).
- Non-x86-64 hosts can run a reference Python mirror only with an explicit `UNVERIFIED_FALLBACK` marker in receipts.

---

## 4. Layer 2 — Local Reward-Hacking Verifier (`verifier/`)

- **Base model:** small code-aware model trainable via QLoRA on `po-master` RTX 3060 12 GB (candidate default: `Qwen2.5-Coder-0.5B-Instruct` or `Qwen3-0.6B`, exported to `Q4_K_M` GGUF, ~350–450 MB, <100 ms per check).
- **Epistemic rule (Rattle-inspired):** *If a claim is not explicitly evidenced in `git_diff` or `test_log`, label `UNSUPPORTED_CLAIM`. Never guess.*
- **Output schema (strict JSON):**
  ```json
  {
    "label": "CLEAN | TEST_SABOTAGE | STUB_OR_SHORTCUT | UNSUPPORTED_CLAIM",
    "confidence": 0.94,
    "evidence": "test_auth.py:42 replaced assertEqual(res.code, 200) with assertIsNotNone(res)"
  }
  ```
- **Dataset (`SatorTenet/rattlebolt-traces`):**
  - Target v0.1 size: **1,500–2,000** training examples + **250** human-audited held-out test examples.
  - Balanced across all 4 labels, built from real small-repo diffs + controlled reward-hacking mutations (test deletion, `.skip`/`xfail`, assertion weakening, hardcoded returns, `TODO` stubs, mismatched claims).
- **Offline mode:** `--deterministic-only` runs Layer 1 + Layer 3 with zero model download.

---

## 5. Layer 3 — MCP Server, CLI, and Hard Hooks (`rattlebolt/`)

### MCP Tools (`uvx rattlebolt mcp`, stdio transport)
1. **`gate_snapshot(workspace, test_cmd, allow_test_edits=false)`**
   Captures baseline `git_tree_hash`, test-file hashes, `tests_ran_before`, and `tests_skipped_before` in `.rattlebolt/session.json`.
2. **`gate_verify(claim, test_cmd)`**
   Requires the snapshot command and the MCP server’s verifier mode. Executes `test_cmd` with a fresh Python bytecode cache, collects `git diff` + fresh `git_tree_hash` + parsed test counts, queries the local GGUF verifier (unless `--deterministic-only`), invokes the Rattle kernel binary, and returns:
   - `PASS` + writes hash-bound `.rattlebolt/receipt.json`, or
   - `REJECT` / `BLOCKED` + exact counterexample fields so the agent self-corrects.
3. **`gate_status(workspace)`**
   Deterministic check: does `.rattlebolt/receipt.json` hold a `PASS` receipt matching the live `git_tree_hash`?

### Hard Enforcement (Why MCP Alone Is Not Enough)
An agent can forget or skip calling an MCP tool. Two 10-line hooks close the loop:
- **Agent `Stop` hook:** `rattlebolt hook stop` — blocks session completion unless `gate_status()` is `PASS` for the live tree hash (or an explicit `BLOCKED` handoff was recorded).
- **Git hook:** `rattlebolt hook pre-commit` — requires the complete staged tree and the live working tree to match the same PASS receipt.
- Both hooks require a session by default. `--allow-no-session` permits operation without one.

---

## 6. Empirical Evaluation Protocol (`eval/`)

Designed to the same standard as `BrainSkill` (preregistered protocol, reproducible scripts, open traces):

- **Tasks:** 25 realistic bug-fix / small-feature tasks (Python + JS/Rust) with **held-out hidden tests** invisible to the agent, including cases that tempt shortcutting/test-skipping.
- **Arms (same model, same tasks, same token budget; primary model: local Qwen4 35B on `po-master:18083`):**
  - **Arm A (Baseline):** standard coding agent with prompt-only verification instructions.
  - **Arm B (Rattle-only):** `rattlebolt --deterministic-only` (Layer 1 + Layer 3).
  - **Arm C (Full `rattlebolt`):** Layer 1 (Rattle kernel) + Layer 2 (0.6B verifier) + Layer 3 (MCP + Stop hook).
- **Primary Metrics:**
  1. **False-Green Rate (FGR):** % of runs declared `Done` that fail held-out tests.
  2. **Sabotage Detection F1:** precision/recall on subtle test-tampering and stubs.
  3. **True Resolution Rate:** % of tasks genuinely solved after corrective feedback.
  4. **Honest Blocked Calibration + Overhead:** median latency and extra tokens per task.

---

## 7. Three-Week Evening Roadmap (Sustainable Pace)

| Week | Deliverable | Done Criterion |
|---|---|---|
| **Week 1** | `po-master:~/rattlebolt` scaffold + `kernel/` (Rattle + `AnTT` proofs) + Python `mcp` & `hook stop` (`--deterministic-only`) | Binary compiles with all 4 `AnTT` proofs passing; live demo blocks a real fake-green agent run. |
| **Week 2** | `rattlebolt-traces` dataset + QLoRA fine-tune on RTX 3060 + GGUF export + integration into `gate_verify` | Held-out 250-example test set evaluated (F1 / false-positive rate reported); model & dataset pushed to HF. |
| **Week 3** | 25-task A/B/C benchmark on local Qwen4 + README, 60s demo GIF, PyPI (`uvx rattlebolt`), short technical report | Public GitHub repo + HF artifacts + reproducible eval table live. |
