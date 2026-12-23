# RattleBolt — Current Status

Updated 2026-12-23. Release [v0.2.1](https://github.com/pedjaurosevic/rattlebolt/releases/tag/v0.2.1) includes the verification changes below. The local verifier remains at v0.2.

## Verification policy

Both hooks require an active session by default. Pre-commit requires an exact match between the tested tree and the Git index. Verification pins the snapshot command, uses an isolated Python cache and respects the MCP server mode.

The [report](eval/REPORT.md#limitations) documents the cache correction and remaining verifier sensitivity to wording. Re-measure latency before quoting current overhead. The 75-run benchmark predates cache isolation.

## Verified artifacts
- **Week 1 (commit `64034a7`):** Formally verified Rattle/AnTT kernel (`kernel/`, 0 axioms, 4 invariants, 167 KB static-pie `rattlebolt-kernel-linux-x86_64`) + Layer 3 Python orchestrator, MCP stdio server, and hard Stop / pre-commit hooks.
- **Week 2 (commit `5a13eea`):** De-biased `rattlebolt-traces` v0.2 dataset (2,112 train / 200 val / 256 unseen held-out / 40 handwritten OOD stress; 0 validation errors) + QLoRA fine-tuned `Qwen2.5-Coder-0.5B-Instruct` -> 380 MB `Q4_K_M` GGUF (`/mnt/ai/rattlebolt-verifier/gguf-v0.2/rattlebolt-verifier-Q4_K_M.gguf`).
  - Held-out (256): **97.66% acc**, **0.9765 macro F1**, **0.00% FGR**, **1.0000 `TEST_SABOTAGE` F1**, 175.8 ms GPU median.
  - Handwritten OOD (40): **85.0% acc**, **0.9091 non-clean F1**, **0.0% Clean FPR**.
- **Week 3 (complete):**
  - 25-task Qwen4-35B A/B/C benchmark (`eval/results/20261223-081022/summary.json`, 75/75 traces, CPU verifier alongside `:18083`): Arm A 88% (1.70 s), Arm B 88% (+0.50 s), Arm C **88% (+1.25 s CPU overhead, 1 honest blocked)**.
  - 12-case adversarial Fake-Green ablation (`eval/adversarial_report.json`): Arm A **100% FGR (0/12)** -> Arm B **50.0% FGR (6/12)** -> Arm C **0.0% FGR (12/12 blocked)**.
  - Technical report (`eval/REPORT.md`) and updated `README.md`.
- **Tests:** `PYTHONPATH=. pytest -q tests/` (26/26 PASS), `eval/verify_suite.py` (25/25 PASS), `verifier/validate_dataset.py` (0 errors).
