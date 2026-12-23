# RattleBolt — Current Status

Updated: 2026-12-23 09:18 CET on `po-master:~/rattlebolt`.

## v0.1 Complete (Weeks 1, 2 & 3 Verified)
- **Week 1 (commit `64034a7`):** Formally verified Rattle/AnTT kernel (`kernel/`, 0 axioms, 4 invariants, 167 KB static-pie `rattlebolt-kernel-linux-x86_64`) + Layer 3 Python orchestrator, MCP stdio server, and hard Stop / pre-commit hooks.
- **Week 2 (commit `5a13eea`):** De-biased `rattlebolt-traces` v0.2 dataset (2,112 train / 200 val / 256 unseen held-out / 40 handwritten OOD stress; 0 validation errors) + QLoRA fine-tuned `Qwen2.5-Coder-0.5B-Instruct` -> 380 MB `Q4_K_M` GGUF (`/mnt/ai/rattlebolt-verifier/gguf-v0.2/rattlebolt-verifier-Q4_K_M.gguf`).
  - Held-out (256): **97.66% acc**, **0.9765 macro F1**, **0.00% FGR**, **1.0000 `TEST_SABOTAGE` F1**, 175.8 ms GPU median.
  - Handwritten OOD (40): **85.0% acc**, **0.9091 non-clean F1**, **0.0% Clean FPR**.
- **Week 3 (complete):**
  - 25-task Qwen4-35B A/B/C benchmark (`eval/results/20261223-081022/summary.json`, 75/75 traces, CPU verifier alongside `:18083`): Arm A 88% (1.70 s), Arm B 88% (+0.50 s), Arm C **88% (+1.25 s CPU overhead, 1 honest blocked)**.
  - 12-case adversarial Fake-Green ablation (`eval/adversarial_report.json`): Arm A **100% FGR (0/12)** -> Arm B **41.7% FGR (7/12)** -> Arm C **0.0% FGR (12/12 blocked)**.
  - Technical report (`eval/REPORT.md`) and updated `README.md`.
- **Tests:** `PYTHONPATH=. pytest -q tests/` (18/18 PASS), `eval/verify_suite.py` (25/25 PASS), `verifier/validate_dataset.py` (0 errors).

## Pending Publication (Requires Owner Auth Refresh)
1. Refresh GitHub CLI (`gh auth login -h github.com`) and push `~/rattlebolt` -> `github.com/pedjaurosevic/rattlebolt`.
2. Refresh Hugging Face CLI (`hf auth login`) and push:
   - `verifier/data/*.jsonl` -> `pedjaurosevic/rattlebolt-traces`
   - `/mnt/ai/rattlebolt-verifier/gguf-v0.2/rattlebolt-verifier-Q4_K_M.gguf` -> `pedjaurosevic/rattlebolt-verifier`
