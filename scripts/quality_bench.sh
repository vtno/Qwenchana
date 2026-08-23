#!/usr/bin/env bash
# Quality A/B: run dflash benchmark (accuracy) against the CURRENTLY served
# model (served-model-name label is the same for both checkpoints).
# Usage: ./scripts/quality_bench.sh <label>    (label = w4a16 | nvfp4)
set -u
cd "$(dirname "$0")/.."
LABEL=$1
OUT=bench/H_w4a16_autoround/quality_${LABEL}
mkdir -p "$OUT"
for ds in gsm8k humaneval; do
  echo "=== $LABEL / $ds start $(date -u +%T) ==="
  .venv/bin/dflash benchmark openai \
    --base-url http://127.0.0.1:8000 \
    --model unsloth/Qwen3.8-27B-NVFP4 \
    --dataset "$ds" --num-prompts 128 --concurrency 1 \
    --reasoning high --max-new-tokens 4096 \
    --temperature 1 --top-p 0.95 --top-k 20 > "$OUT/${ds}.log" 2>&1
  echo "=== $LABEL / $ds rc=$? $(date -u +%T) ==="
done
echo "QUALITY-${LABEL}-DONE"
