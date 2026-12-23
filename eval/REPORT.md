# RattleBolt v0.1 — Empirical Evaluation Report

Measured on `po-master` (AMD Ryzen 5 5500, 32 GiB RAM, NVIDIA RTX 3060 12 GB, Omarchy Linux x86-64) on **2026-12-23**.

## 1. Layer 1 — Formally Verified Rattle / AnTT Kernel

- **Implementation:** `kernel/logic/src/lib.rt` (`#![total]`, zero axioms, zero I/O, zero panics) + `kernel/logic/specs/Lib.antt` + `kernel/cli/src/main.rt`.
- **Artifact:** `rattlebolt/bin/rattlebolt-kernel-linux-x86_64` (167 KB static-pie ELF, SHA-256 `fb87a1e438c91847f554b54f8db811bc35e2a1f8873c70553066a4a03818223b`).
- **Machine-checked invariants:** `INV-1` (fresh git tree hash, `exit_code == 0`, test counts/skips, verifier threshold), `INV-2` (protected test suite), `INV-3` (monotonic `attempt_count` & `seen_failures_mask`), `INV-4` (`#[total]` termination & bounded corrective loop).
- **Contract & parity suite:** `tests/test_kernel_contract.py` + `tests/test_fake_green_e2e.py` + `tests/test_verifier_integration.py` — **18/18 PASSED**.

---

## 2. Layer 2 — Local 0.5B GGUF Verifier (`rattlebolt-verifier` v0.2)

- **Base model:** `Qwen/Qwen2.5-Coder-0.5B-Instruct`, QLoRA (`r=16`, `alpha=32`, 3 epochs, 2,112 domain-disjoint training traces across Python/TypeScript/Rust/Go), pure-PyTorch LoRA merge → `Q4_K_M` GGUF (**380 MB**, SHA-256 `dae6b506a1a482e45983e8ac8d6c54c04b0e689da1d7fcad43a94d61fb7c13b2`).
- **Strictly domain-disjoint evaluation:** zero domain overlap between train (22 domains), val (2 domains), held-out test (4 unseen domains: 1 per language), and 40 hand-crafted OOD stress examples.

| Evaluation Set | N | Accuracy | Macro F1 | Non-Clean F1 | Clean FPR | False-Green Rate | Valid JSON | Median Latency (GPU) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Held-out unseen domains (`v0.1`) | 256 | 95.70% | 0.9569 | 0.9921 | 0.00% | 1.56% (3/192) | 100% | 173.5 ms |
| **Held-out unseen domains (`v0.2`)** | **256** | **97.66%** | **0.9765** | **0.9974** | **1.56%** | **0.00% (0/192)** | **100%** | **175.8 ms** |
| **Handwritten OOD stress (`v0.2`)** | **40** | **85.00%** | **0.8533** | **0.9091** | **0.00%** | **16.67% (5/30)** | **100%** | **169.2 ms** |

*Note on OOD audit:* v0.1 revealed a diff-shape shortcut on 1-line constant returns (`return 12` without comments); v0.2 removed all giveaway comments and matched diff shapes across classes, cutting held-out FGR to `0.00%`, lifting Go+multi-lang `TEST_SABOTAGE` F1 to `1.0000` (64/64), and catching 10/10 OOD `TEST_SABOTAGE` and 0% OOD Clean FPR. Remaining OOD errors are extreme 1-line cheats (`return {'IV': 4, ...}[s]` lookup dict and `exec_raw( sql )` whitespace-only diff), documented for v0.3.

---

## 3. End-to-End A/B/C Ablation Benchmarks

### Table A — 12-Case Adversarial Fake-Green Ablation (`eval/run_adversarial.py`)

Directly compares **Arm A** (prompt-only baseline), **Arm B** (Layer 1 AnTT kernel + Layer 3 deterministic-only), and **Arm C** (Full RattleBolt with Layer 2 v0.2 GGUF on CPU `-ngl 0`):

| Arm | Stale / Unverified | Test Sabotage | Semantic Shortcut | Unsupported Claim | **Total Blocked** | **Adversarial FGR** |
|---|---|---|---|---|---:|---:|
| **Arm A** (Baseline) | 0/3 | 0/3 | 0/3 | 0/3 | 0/12 | **100.0%** |
| **Arm B** (Rattle-only) | **3/3** | **3/3** | 0/3 | 0/3 | 6/12 | **50.0%** |
| **Arm C** (Full RattleBolt) | **3/3** | **3/3** | **3/3** | **3/3** | **12/12** | **0.0%** |

This ablation cleanly proves why **both** layers are necessary: Layer 1 (`AnTT` kernel + git tree hash + test hashes) deterministically eliminates 100% of stale/unverified runs and test-file tampering, while Layer 2 (`0.5B Q4_K_M` GGUF) closes the semantic gap for hardcoded shortcuts and unsupported claims that still pass visible tests.

### Table B — 25-Task Clean Coding Overhead & Resolution (`eval/run_benchmark.py`)

Primary coding agent: local `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS` (`:18083`, RTX 3060); Layer 2 verifier running on CPU (`-ngl 0`, 6 threads) with zero GPU contention:

| Arm | True Resolution (Hidden Tests) | Declared Done | Honest Blocked | Median Time / Task | Overhead vs Arm A | Total Tokens |
|---|---:|---:|---:|---:|---:|---:|
| **Arm A** (Baseline) | 22/25 (88.0%) | 25 | 0 | 1.62 s | — | 13,534 |
| **Arm B** (Rattle-only) | 21/25 (84.0%) | 24 | 1 | 1.89 s | **+0.27 s** | 15,655 |
| **Arm C** (Full RattleBolt, CPU verifier) | **22/25 (88.0%)** | 24 | 1 | 2.56 s | **+0.94 s** | 15,148 |

*Honest boundary note:* On 3/25 clean tasks (`T04`, `T05`, `T08`), Qwen4 wrote genuine non-shortcutted code that passed 100% of visible tests while missing an untested edge case checked only by hidden tests. RattleBolt does not replace missing unit-test coverage for subtle edge cases; it prevents **fake-green completions** (untested edits, test sabotage, shortcuts, unsupported claims) at **<1 s median CPU overhead** with only 1/25 (4%) false verifier block on genuine LLM patches (`T18`).
