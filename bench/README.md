# Benchmark back-trace log

## Baseline config (A: MTP OFF)
- Date: 2026-08-19 19:36-19:54
- Hardware: 2x RTX 3090 (24GB), driver 580.178.04, CUDA 12.9 toolchain
- vLLM 0.27.1 (pip, cu13), torch 2.13.0+cu13, llama-benchy 0.4.0
- Model: unsloth/Qwen3.8-27B-NVFP4 (NVFP4; MTP head weights present but NOT used)
- Serve args: --tensor-parallel-size 2 --max-model-len 262144 --reasoning-parser qwen3
- Env: VLLM_NVFP4_GEMM_BACKEND=marlin, VLLM_TEST_FORCE_FP8_MARLIN=1
- Patches: local humming_utils.py fixes (see ../README.md) - [vLLM #52434](https://github.com/vllm-project/vllm/issues/52434)
- KV: 22.25 GB/GPU used at idle (gpu-memory-utilization default 0.90)
- GPU util during load: 98-100% both GPUs
- IMPORTANT: engine log shows speculative_config=None => speculative decoding (MTP) was OFF in baseline
- Other engine defaults seen in log: enable_prefix_caching=False, enable_chunked_prefill=True,
  compilation_mode=VLLM_COMPILE (inductor + cudagraph FULL_AND_PIECEWISE, capture sizes 1..512)

## Results
- bench_pp.md: pp sweep (pp 2048/8192/32768, tg 128, depth 0/8192/32768)
  - prefill: 2757 / 2502 / 2198 t/s (depth 0); 1883 t/s @ d32768+pp32768
  - gen: 67.8 / 66.3 / 63.7 t/s @ depth 0/8k/32k
- bench_conc.md: concurrency sweep (pp8192 tg256, c 1/4/8/16)
  - prefill total: 2487 / 2422 / 2385 / 2365 t/s
  - gen total: 66.7 / 74.2 / 72.7 / 72.3 t/s  (ceiling ~74)
  - gen peak/req: 68 / 232 / 421 / 752 t/s
  - TTFR: 3.4 / 9.1 / 16.2 / 30.1 s
- gpu_sweep.log (local-only, gitignored): GPU0/GPU1 util + mem during conc sweep

## A/B experiments
- [x] A: MTP OFF (baseline, A_baseline/ (bench_pp.md + bench_conc.md + gpu_sweep.log, last one local-only))
      speculative_config=None in engine log; model_mtp.safetensors loaded only as checkpoint file
- [x] B: MTP ON --speculative-config '{"method":"qwen3_5_mtp","num_speculative_tokens":1}'
      (num_speculative_tokens REQUIRED: config lacks mtp_num_hidden_layers so n_predict=None;
       MTP module in model_mtp.safetensors has 1 layer (mtp.layers.0, 15 tensors))
      Result (B_mtp_on/ (bench_conc_mtp_on.md + bench_single_mtp_on.md)): MTP IS SLOWER - REJECTED
      - c8 tg256: 64.9 t/s total vs 72.7 (MTP OFF)  (-11%)
      - c1 tg128: 34.5 t/s vs 66.7 (MTP OFF)       (-48%)
      - c1 pp8192: 1949 t/s vs 2487 (MTP OFF)
      Cause: BF16 draft head on Ampere costs more than acceptance saves; NVFP4-Marlin
      main weights already fast. Server restored to MTP OFF (2026-08-19 ~21:05).
- [x] C: prefix caching --enable-prefix-caching -- RECOMMEND ENABLED (C_prefix_cache/)
      TTFR @ d32768: 2069ms vs 16501ms (cache hit); tg unchanged 64-66 t/s
- [x] D: VLLM_NVFP4_GEMM_BACKEND=humming -- identical to marlin (D_humming_kernel/) - SKIP
- [x] E: --max-num-batched-tokens 16384 -- prefill +2-3%, gen flat (E_scheduler/) - ADOPTED
      (32768 fails: KV cache too small for 262144 max len)
- [x] F: --kv-cache-dtype fp8 -- no change, no VRAM saving on hybrid (F_kv_fp8/) - SKIP
- [x] G: --watermark 0.03 -- no win, c8 TTFR +11% (within variance), c1 flat (G_scheduler/) - KEEP DEFAULT
- [x] G2: llama.cpp GGUF Q8_0 vs UD-Q4_K_XL -- both slower than vLLM NVFP4 (G_llamacpp_q8/, G_llamacpp_q4/) - KEEP NVFP4
      Q8: 1672 t/s pp c1 (+59% TTFT), 27.6 t/s gen; Q4: 1550 t/s pp c1 (+70% TTFT), 40.8 t/s gen vs 2529/66.9 NVFP4
- [x] H: model swap -> W4A16 INT4 (RedHatAI/Qwen3.8-27B-INT4, compressed-tensors W4A16 G128, Marlin kernel)
      (H_w4a16_autoround/ (README.md + bench_pp.md + bench_conc.md)) - LIVE since 2026-08-22 ~15:44 (served-model-name label unchanged)
      - c1 tg256: 75.5 t/s vs 66.7 NVFP4 (+13%); pp8192 c1: 2416 vs 2487 (-3%)
      - pp sweep gen d0: 78.1/76.0/69.3 vs 67.8/66.3/63.7 (+9..+15%); prefill -0.5..-7%
      - c4/c8/c16 gen total: 71.1/71.2/71.6 vs 74.2/72.7/72.3 (-1..-4%, ~flat); peak/req slightly up
      - CONFIRMED: TTFR +21..+30% at c4-c16 (16.2->21.1s @ c8) at identical prefill t/s,
        reproducible (bench_conc_rerun.md); c1 unaffected (3.4 vs 3.5s); mechanism unexplained
      - OPEN: accuracy pass (gsm8k/mt-bench) before adopting as documented default -> DONE same day:
        gsm8k 0.5625 vs 0.5781 (noise), humaneval 0.7344 vs 0.6875 (+4.7pt) - no degradation, ADOPTED
        (label qwen3.8-27b-w4a16; quality A/B in H_w4a16_autoround/, incl humaneval harness fixes)
- [x] I: DFlash2 spec decode (vLLM PR #52816 backport onto 0.27.1) ->
      shipped as OPT-IN profile `./qcn --dflash` (128k @ +42% c1); baseline stays default (I_dflash/)
      - round 1 (fp8+FlashInfer=PIECEWISE): 53.7 c1 (-29%) -> round 2 (FLASH_ATTN+bf16 unlocks
        FULL graphs): 107 c1 (+42%), 128k ctx, full sweep stable -> round 3: fp8+FLASH_ATTN
        impossible on SM86, so 262k+dflash can't coexist; baseline kept as default
      - needs: bf16 KV + FLASH_ATTN + capture cap <=64 + 128k ctx + util 0.88 + W4A16 drafter
      - patch baked in image (inert without the serve flag); full record + retry notes in I_dflash/README.md

## Final config (baked into serve.sh, live since 2026-08-19 ~21:45; model target switched to
W4A16 2026-08-23 — flags unchanged)
  --tensor-parallel-size 2 --max-model-len 262144 --reasoning-parser qwen3
  --enable-prefix-caching --max-num-batched-tokens 16384
  Env: VLLM_NVFP4_GEMM_BACKEND=marlin (override with VLLM_NVFP4_GEMM_BACKEND=humming)

## vLLM 0.27.1 tunable flags (serve --help=<group>)
- SchedulerConfig: --enable-chunked-prefill (default on), --max-num-batched-tokens (8192),
  --max-num-seqs (256), --max-num-scheduled-tokens, --long-prefill-token-threshold,
  --prefill-schedule-interval, --scheduling-policy
- CacheConfig: --gpu-memory-utilization (0.90), --block-size, --enable-prefix-caching (off),
  --kv-cache-dtype {auto,bfloat16,float16,fp8,...,nvfp4}, --kv-cache-memory-bytes,
  --kv-offloading-backend {lmcache,native}
- Speculative: --speculative-config/-sc (JSON: method, num_speculative_tokens, model), legacy
  --spec-method/--spec-model/--spec-tokens
- ModelConfig: --runner {auto,draft,generate,pooling}

## Replay commands
- pp sweep:  .venv/bin/llama-benchy --base-url http://localhost:8000/v1 --model unsloth/Qwen3.8-27B-NVFP4 --pp 2048 8192 32768 --tg 128 --depth 0 8192 32768 --runs 2 --latency-mode generation --extra-body '{"chat_template_kwargs":{"enable_thinking":false}}' --save-result bench_pp.md --format md
- conc sweep: .venv/bin/llama-benchy --base-url http://localhost:8000/v1 --model unsloth/Qwen3.8-27B-NVFP4 --pp 8192 --tg 256 --concurrency 1 4 8 16 --runs 2 --latency-mode generation --extra-body '{"chat_template_kwargs":{"enable_thinking":false}}' --save-result bench_conc.md --format md