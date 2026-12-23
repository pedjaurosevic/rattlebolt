#!/usr/bin/env bash
# Convert merged HF checkpoint to f16 GGUF and quantize to Q4_K_M on po-master.
set -euo pipefail

MERGED_DIR="${1:-/mnt/ai/rattlebolt-verifier/run-v0.1/merged_hf}"
OUT_DIR="${2:-/mnt/ai/rattlebolt-verifier/gguf}"
QUANT="${3:-Q4_K_M}"

CONVERTER="${LLAMA_CONVERT_PY:-$HOME/model-local/tools/llama.cpp/convert_hf_to_gguf.py}"
QUANTIZE_BIN="${LLAMA_QUANTIZE_BIN:-$HOME/lab/unsloth-studio/home/llama.cpp/llama-quantize}"
PY_BIN="${TRAIN_PYTHON:-python3}"

test -d "$MERGED_DIR" || { echo "Missing merged HF dir: $MERGED_DIR" >&2; exit 1; }
test -f "$CONVERTER" || { echo "Missing convert_hf_to_gguf.py at $CONVERTER" >&2; exit 1; }
test -x "$QUANTIZE_BIN" || { echo "Missing llama-quantize at $QUANTIZE_BIN" >&2; exit 1; }

mkdir -p "$OUT_DIR"
F16_OUT="$OUT_DIR/rattlebolt-verifier-f16.gguf"
Q_OUT="$OUT_DIR/rattlebolt-verifier-${QUANT}.gguf"

echo "1) Converting HF -> F16 GGUF: $F16_OUT"
"$PY_BIN" "$CONVERTER" "$MERGED_DIR" --outfile "$F16_OUT" --outtype f16

echo "2) Quantizing F16 -> $QUANT: $Q_OUT"
"$QUANTIZE_BIN" "$F16_OUT" "$Q_OUT" "$QUANT"

ls -lh "$Q_OUT"
sha256sum "$Q_OUT"
