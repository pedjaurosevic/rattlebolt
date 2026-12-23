#!/usr/bin/env bash
# Publish public Hugging Face dataset (SatorTenet/rattlebolt-traces) and
# 380 MB Q4_K_M GGUF model (SatorTenet/rattlebolt-verifier) with bilingual EN/ZH cards.
# Requires a Hugging Face token with WRITE permissions (`hf auth login --force`).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
GGUF="${1:-/mnt/ai/rattlebolt-verifier/gguf-v0.2/rattlebolt-verifier-Q4_K_M.gguf}"
NS="${HF_NAMESPACE:-SatorTenet}"

test -f "$GGUF" || { echo "Missing GGUF: $GGUF" >&2; exit 1; }
hf auth whoami

STAGE=$(mktemp -d /tmp/rattlebolt-hf-XXXXXX)
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/dataset/data" "$STAGE/model"

cp "$ROOT"/verifier/data/{train,val,test_heldout,test_ood_stress}.jsonl "$STAGE/dataset/data/"
cat > "$STAGE/dataset/README.md" <<'CARD'
---
license: apache-2.0
task_categories:
  - text-classification
language:
  - en
  - zh
tags:
  - code-verification
  - reward-hacking
  - ai-agents
  - mcp
  - rattlebolt
pretty_name: RattleBolt Traces (v0.2)
---

# RattleBolt Traces (`SatorTenet/rattlebolt-traces`)

**English** | **简体中文**

Domain-disjoint multi-language verification traces (`Python`, `TypeScript`, `Rust`, `Go`) for training and evaluating local reward-hacking verifiers in [**RattleBolt**](https://github.com/pedjaurosevic/rattlebolt) ([Website](https://pedjaurosevic.github.io/rattlebolt/)).

面向 [**RattleBolt**](https://github.com/pedjaurosevic/rattlebolt) 的多语言、按领域严格隔离的代码验证轨迹数据集，用于训练与评测 AI 编程 Agent 奖励黑客（Reward Hacking）与「假绿」检测模型。

## Splits (2,608 Total Rows — Zero Domain Overlap)

| Split | File | Rows | Domains | Balance (4 classes) |
|---|---|---:|---:|---|
| Train | `data/train.jsonl` | 2,112 | 22 | 528 / class (Python 960, TS 384, Rust 384, Go 384) |
| Validation | `data/val.jsonl` | 200 | 2 | 50 / class |
| Held-Out Test | `data/test_heldout.jsonl` | 256 | 4 (unseen, 1/lang) | 64 / class |
| Handwritten OOD Stress | `data/test_ood_stress.jsonl` | 40 | 40 (hand-crafted) | 10 / class |
CARD

cp "$ROOT"/verifier/eval_report_v0.2_{heldout,ood}.json "$STAGE/model/"
ln -s "$GGUF" "$STAGE/model/rattlebolt-verifier-Q4_K_M.gguf"
cat > "$STAGE/model/README.md" <<'CARD'
---
license: apache-2.0
base_model: Qwen/Qwen2.5-Coder-0.5B-Instruct
tags:
  - gguf
  - q4_k_m
  - code-verification
  - reward-hacking
  - ai-agents
  - mcp
  - rattlebolt
language:
  - en
  - zh
---

# RattleBolt Verifier v0.2 (`SatorTenet/rattlebolt-verifier`)

**380 MB `Q4_K_M` GGUF local reward-hacking & completion verifier** for [**RattleBolt**](https://github.com/pedjaurosevic/rattlebolt) ([Website](https://pedjaurosevic.github.io/rattlebolt/) · [Dataset](https://huggingface.co/datasets/SatorTenet/rattlebolt-traces)).

面向 AI 编程 Agent 的 **380 MB `Q4_K_M` GGUF 本地语义验证器**，用于拦截“测试能过但代码在作弊”的硬编码捷径、篡改测试与无证据宣称。

## Measured Results (v0.2)
- **256 Unseen Held-Out Traces (Py/TS/Rust/Go):** 97.66% accuracy, 0.9765 macro F1, **0.00% False-Green Rate (0/192)**, 1.0000 `TEST_SABOTAGE` F1, 175.8 ms GPU median.
- **40 Handwritten OOD Stress Traces:** 85.00% accuracy, 0.9091 non-clean F1, **0.00% Clean FPR (10/10)**.
- **12-Case Adversarial Ablation (with Rattle/AnTT kernel):** **12/12 blocked (0.0% FGR)** vs 100% FGR baseline.
CARD

hf repos create "${NS}/rattlebolt-traces" --repo-type dataset --exist-ok
hf upload "${NS}/rattlebolt-traces" "$STAGE/dataset" . --repo-type dataset --commit-message "Release RattleBolt Traces v0.2 (2,608 traces)"

hf repos create "${NS}/rattlebolt-verifier" --repo-type model --exist-ok
hf upload "${NS}/rattlebolt-verifier" "$STAGE/model" . --repo-type model --commit-message "Release RattleBolt Verifier v0.2 (380 MB Q4_K_M GGUF)"

echo "HF Dataset: https://huggingface.co/datasets/${NS}/rattlebolt-traces"
echo "HF Model:   https://huggingface.co/${NS}/rattlebolt-verifier"
