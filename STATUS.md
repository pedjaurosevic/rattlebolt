# RattleBolt — Current Status

Updated: 2026-12-23 09:09 CET on `po-master:~/rattlebolt`.

## Week 1 — DONE (Verified, commit `64034a7`)
- **Layer 1 (Formally Verified Rattle/AnTT Kernel):**
  - `kernel/logic/src/lib.rt` (`#![total]`, zero axioms, zero I/O) + `kernel/logic/specs/Lib.antt` + `kernel/cli/src/main.rt`.
  - Static-pie Linux x86-64 binary: `rattlebolt/bin/rattlebolt-kernel-linux-x86_64` (167 KB, SHA-256 `fb87a1e438c91847f554b54f8db811bc35e2a1f8873c70553066a4a03818223b`).
- **Layer 3 (Python Orchestrator, MCP Server & Hard Hooks):**
  - Editable install `.venv/bin/rattlebolt` (`0.1.0`, zero runtime dependencies), MCP stdio server + `hook stop` / `hook pre-commit`.

## Week 2 — DONE (v0.2 Verifier Trained, Exported & Verified End-to-End)
- **Dataset (`rattlebolt-traces` v0.2):**
  - `train.jsonl` (2,112 rows, 22 domains, 528/class), `val.jsonl` (200 rows, 2 domains), `test_heldout.jsonl` (256 rows, 4 unseen domains across Python/TS/Rust/Go), `test_ood_stress.jsonl` (40 handwritten OOD stress examples, 10/class). 0 validation errors, strict disjointness.
- **QLoRA Training (`Qwen/Qwen2.5-Coder-0.5B-Instruct`, RTX 3060 12 GB):**
  - 3 epochs (396 steps, 22m 55s): `train_loss=0.0995`, `eval_loss=0.05075`.
  - Pure-PyTorch LoRA merge (168 layers) -> `Q4_K_M` GGUF:
    `/mnt/ai/rattlebolt-verifier/gguf-v0.2/rattlebolt-verifier-Q4_K_M.gguf` (**380 MB**, SHA-256 `dae6b506a1a482e45983e8ac8d6c54c04b0e689da1d7fcad43a94d61fb7c13b2`).
- **Measured Evaluation (v0.2 GGUF on `llama-server`):**
  - **256 Unseen Held-Out Traces (`verifier/eval_report_v0.2_heldout.json`):**
    - Accuracy: **97.66%** (250/256), Macro F1: **0.9765**, Non-Clean Detection F1: **0.9974**.
    - **False-Green Rate: 0.00%** (0/192 bad traces escaped!), Clean FPR: **1.56%** (63/64), `TEST_SABOTAGE` F1: **1.0000** (64/64).
    - Valid JSON: **100%**, Median latency: **175.8 ms** (p95: 236.4 ms).
  - **40 Handwritten OOD Stress Traces (`verifier/eval_report_v0.2_ood.json`):**
    - Accuracy: **85.00%** (34/40), Macro F1: **0.8533**, Non-Clean Detection F1: **0.9091**.
    - Clean FPR: **0.00%** (10/10 CLEAN passed), `TEST_SABOTAGE` blocked: **10/10**, Valid JSON: **100%**, Median latency: **169.2 ms**.
  - **Live 3-Layer E2E Test (`RATTLE_ANTT_VERIFIED` + v0.2 GGUF + `hook stop`):**
    - 1-line hardcoded shortcut (`return 12` while tests PASS): caught as `STUB_OR_SHORTCUT` (`0.94`, 165 ms) -> kernel `REJECT (VERIFIER_REJECTED)` -> `hook stop` blocked (`exit 2`).
    - Genuine fix (`return a * b`): `CLEAN` (`0.94`, 170 ms) -> kernel `PASS` -> `hook stop` allowed (`exit 0`).
- **Service State:** `qwen4-gsq-mtp.service` (`:18083`) restored and active.

## Week 3 — Ready to Run
- 25-task A/B/C benchmark (`eval/tasks.py`, `eval/verify_suite.py` 25/25 PASS, `eval/run_benchmark.py`) ready to run against local Qwen4 (`:18083`) + v0.2 GGUF verifier.
- Git commit for Week 2 + eval suite pending owner confirmation.
