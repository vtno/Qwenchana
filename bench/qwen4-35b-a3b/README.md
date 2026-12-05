# Qwen4-35B-A3B Benchmarks (2x RTX 3090, NVLink `NV4`)

Hardware: **2x NVIDIA GeForce RTX 3090 (24 GB)** with **NVLink (`NV4`)**, driver `580.178.04`, 125 GiB host RAM.

## Tier 4: DFlash2 + FP8 KV (`491,520` context)

- **Checkpoint:** `Tech2wild/Qwen4-35B-A3B-W4A16-FP8PLE` (INT4 W4A16 G32 experts, Qwen official FP8 n-gram/PLE table disk-offloaded, BF16 attention/shared/vision/MTP)
- **Drafter:** `RadixArk/Qwen4-35B-A3B-Dflash2` (`k=7`, drafter KV in BF16)
- **Image:** `vllm/vllm-openai@sha256:63a160daa7b2c7eac713d2097c6d84d52d4ccf9a935788acdd610a563d39d286` + `patches/qwen4-dflash2-taps.patch`
- **Flags:** TP2 (`NCCL_P2P_LEVEL=NVL`), `--kv-cache-dtype fp8 --block-size 2304`, `--max-model-len 491520`, `--gpu-memory-utilization 0.94`, `--engram-config.disk_offload true`, `--enable-auto-tool-choice --tool-call-parser qwen4 --reasoning-parser qwen4`
- **Observed VRAM & KV pool:** ~21.4 GiB / 24.6 GiB per GPU, **612,976-token** KV cache pool (`1.25x` concurrency at 491k)

### Measured results (`ab_spec.py` -> [`tier4_dflash2_fp8kv_491k.json`](tier4_dflash2_fp8kv_491k.json))

Every prompt has a random prefix tag (prefix cache bypassed), `reasoning_effort: "none"`, 512 tokens out.

| Workload | Decode / Aggregate | Per-stream (c4) | Acceptance Length (AL) | Accept rate |
| --- | --- | --- | --- | --- |
| **Prose c1 (sampled)** | **153.8 tok/s** (runs: 160.9, 150.2, 150.3) | — | 2.100 | 15.7% |
| **Code c1 (sampled)** | **317.8 tok/s** (runs: 309.3, 343.1, 301.1) | — | 4.314 | 47.3% |
| **Prose c1 (greedy)** | **155.9 tok/s** (runs: 154.7, 157.1) | — | 2.073 | 15.3% |
| **Code c1 (greedy)** | **345.2 tok/s** (runs: 328.6, 361.8) | — | 4.614 | 51.6% |
| **Prose c4 (sampled)** | **372.4 tok/s** total | 95.7 – 100.9 tok/s | 2.060 | 15.1% |
| **Code c4 (sampled)** | **686.0 tok/s** total | 177.4 – 207.4 tok/s | 4.027 | 43.2% |

| Prefill (TTFT) | Prompt tokens | TTFT | Effective prefill |
| --- | --- | --- | --- |
| Short | 41 | **0.099 s** | — |
| ~2.3K | 2,303 | **0.587 s** | ~3,920 tok/s |
| ~9.1K | 9,082 / 9,083 | **1.361 s / 1.318 s** | **~6,700–6,900 tok/s** |

### Comparison vs Qwen3.8-27B (`bench/qwen3.8-27b/`)

| Stack (2x RTX 3090, TP2) | c1 decode | Multi-stream aggregate | Max context |
| --- | --- | --- | --- |
| Qwen3.8-27B W4A16 default | ~75.5 tok/s | ~576 tok/s @ c8 | 262,144 |
| Qwen3.8-27B W4A16 + DFlash2 | ~107 tok/s | — | 131,072 |
| **Qwen4-35B-A3B Tier 4 (DFlash2 + FP8 KV)** | **153.8 (prose) / 317.8 (code) tok/s** | **372.4 (prose) / 686.0 (code) tok/s @ c4** | **491,520** |
