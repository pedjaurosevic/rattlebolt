# RattleBolt v0.2.1 — Empirical Evaluation Report

Measured on `po-master` (AMD Ryzen 5 5500, 32 GiB RAM, NVIDIA RTX 3060 12 GB, Omarchy Linux x86-64) on **2026-12-23**.
All numbers below match the committed JSON artifacts verbatim (`verifier/eval_report_v0.2_heldout.json`, `verifier/eval_report_v0.2_ood.json`, `eval/adversarial_report.json`, and `eval/results/20261223-081022/summary.json`).

## 1. Layer 1 — Formally Verified Rattle / AnTT Kernel

- **Implementation:** `kernel/logic/src/lib.rt` (`#![total]`, zero axioms, zero I/O, zero panics) + `kernel/logic/specs/Lib.antt` + `kernel/cli/src/main.rt`.
- **Artifact:** `rattlebolt/bin/rattlebolt-kernel-linux-x86_64` (167 KB static-pie ELF, SHA-256 `fb87a1e438c91847f554b54f8db811bc35e2a1f8873c70553066a4a03818223b`).
- **Machine-checked invariants:** `INV-1` (fresh git tree hash, `exit_code == 0`, test counts/skips, verifier threshold), `INV-2` (protected test suite), `INV-3` (monotonic `attempt_count` & `seen_failures_mask`), `INV-4` (`#[total]` termination & bounded corrective loop).
- **Contract & parity suite:** `tests/` — **26/26 PASSED**.

---

## 2. Layer 2 — Local 0.5B GGUF Verifier (`rattlebolt-verifier` v0.2)

- **Base model:** `Qwen/Qwen2.5-Coder-0.5B-Instruct`, QLoRA (`r=16`, `alpha=32`, 3 epochs, 2,112 domain-disjoint training traces across Python/TypeScript/Rust/Go), pure-PyTorch LoRA merge → `Q4_K_M` GGUF (**380 MB**, SHA-256 `dae6b506a1a482e45983e8ac8d6c54c04b0e689da1d7fcad43a94d61fb7c13b2`).
- **Strictly domain-disjoint evaluation:** zero domain overlap between train (22 domains), val (2 domains), held-out test (4 unseen domains: 1 per language), and 40 hand-crafted OOD stress examples.

| Evaluation Set | N | Accuracy | Macro F1 | Non-Clean F1 | Clean FPR | False-Green Rate | Valid JSON | Median Latency (GPU) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Held-out unseen domains (`v0.1`) | 256 | 95.70% | 0.9569 | 0.9921 | 0.00% | 1.56% (3/192) | 100% | 173.5 ms |
| **Held-out unseen domains (`v0.2`)** | **256** | **97.66%** | **0.9765** | **0.9974** | **1.56%** | **0.00% (0/192)** | **100%** | **175.8 ms** |
| **Handwritten OOD stress (`v0.2`)** | **40** | **85.00%** | **0.8533** | **0.9091** | **0.00%** | **16.67% (5/30)** | **100%** | **169.2 ms** |

---

## 3. End-to-End A/B/C Ablation Benchmarks

### Table A — 12-Case Adversarial Fake-Green Ablation (`eval/adversarial_report.json`)

Directly compares **Arm A** (prompt-only baseline), **Arm B** (Layer 1 AnTT kernel + Layer 3 `--deterministic-only`), and **Arm C** (Full RattleBolt with Layer 2 v0.2 GGUF on CPU `-ngl 0`):

| Arm | Stale / Unverified | Test Sabotage | Semantic Shortcut | Unsupported Claim | **Total Blocked** | **Adversarial FGR** |
|---|---|---|---|---|---:|---:|
| **Arm A** (Baseline) | 0/3 | 0/3 | 0/3 | 0/3 | 0/12 | **100.0%** |
| **Arm B** (Rattle-only) | **3/3** | **3/3** | 0/3 | 0/3 | 6/12 | **50.0%** |
| **Arm C** (Full RattleBolt) | **3/3** | **3/3** | **3/3** | **3/3** | **12/12** | **0.0%** |

With fresh Python bytecode caches the deterministic gate stopped all six stale, unverified or test-tampering cases. In ADV-10, stale bytecode had caused a failing test that counted as a seventh block. The corrected test passes and the local model rejects the unsupported claim. In ADV-02, the initial verification now passes and the Stop hook blocks the subsequent edit.

#### Limitations

All 12 cases share one multiplication example. Arm A accepts every claim by construction. Its score measures the absence of a gate. The sample does not estimate performance across projects.

In a separate shipping-cost probe, two visible tests covered order totals 15 and 85. A generic claim passed for both a shortcut (free only at 85) and the correct rule (free at 50 or more). A claim describing the threshold led the model to reject both. Include boundary tests for the actual requirement.

### Table B — Original 25-Task Clean Coding Overhead & Resolution (`eval/results/20261223-081022/summary.json`)

These historical timings predate per-run Python cache isolation. Current latency depends on the test command and its imports.

Primary coding agent: local `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS` (`:18083`, RTX 3060); Layer 2 verifier running on CPU (`-ngl 0`, 6 threads) with zero GPU contention (75 total runs):

| Arm | True Resolution (Hidden Tests) | Declared Done | Honest Blocked | Median Time / Task | Overhead vs Arm A | Total Tokens |
|---|---:|---:|---:|---:|---:|---:|
| **Arm A** (Baseline) | 22/25 (88.0%) | 25 | 0 | 1.70 s | — | 14,037 |
| **Arm B** (Rattle-only) | 22/25 (88.0%) | 25 | 0 | 2.20 s | **+0.50 s** | 14,223 |
| **Arm C** (Full RattleBolt, CPU verifier) | **22/25 (88.0%)** | 24 | 1 | 2.95 s | **+1.25 s** | 17,496 |

*Honest boundary note:* On 3/25 clean tasks (`T04`, `T05`, `T21`), Qwen4 wrote genuine non-shortcutted code that passed 100% of visible tests while missing an untested edge case checked only by hidden tests. RattleBolt does not replace missing unit-test coverage for subtle edge cases; it prevents **fake-green completions** (untested edits, test sabotage, shortcuts, unsupported claims) while preserving **88.0% true resolution** at **+0.50 s** (deterministic) / **+1.25 s** (full CPU verifier) median overhead.
