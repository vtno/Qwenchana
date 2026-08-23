# I: DFlash2 speculative decoding (vLLM PR #52816 backport)

Date: 2026-08-22/23. Target: W4A16 (H). Verdict: **REJECTED — net loss on
this stack**; compose reverted to the H configuration.

## What was tried

- `patches/vllm-0.27.1-dflash2-52816-backport.patch` — vendored from
  syv-ai/qwen38-27b-rtx3090 (Apache-2.0): vLLM PR #52816 ("DFlash2: local
  convolution + candidate selector", merged to vllm main 2026-08-21, not in
  any release) backported onto 0.27.1. Baked into the image (inert unless
  --speculative-config is passed).
- Drafter: `syvai/Qwen3.8-27B-DFlash2-W4A16` (1.2 GB requantized;
  `z-lab/Qwen3.8-27B-DFlash2` bf16 also downloaded, 3.6 GB), served via
  `--speculative-config '{"method":"dflash","model":...,"num_speculative_tokens":7}'`
- Required supporting changes found by iteration: fp8 KV cache (drafter VRAM
  pushed the 262k pool under minimum), cudagraph capture capped at batch 64
  (default captures to 512 -> boot OOM on 24 GB cards), max-model-len 192k
  (262k left zero transient slack -> runtime OOM on ~440 MiB verify buffers),
  gpu-memory-utilization 0.88.

## Results (same llama-benchy replay as H)

| test | H baseline | + DFlash2 | delta |
|---|---:|---:|---|
| tg256 c1 | 75.5 | 53.7 | **-29%** |
| tg256 c4 total | 71.1 | 71.1 | tie |
| tg256 c8 total | 71.2 | 63.3 | -11% |
| tg256 c16 total | 71.6 | 64.6 | -10% |
| pp8192 c1 | 2416 | 2394 | ~flat |

Engine metrics: 7.0 drafts/step proposed, **2.23 tokens accepted/step**
(17,970 accepted / 8,054 steps) vs ~3.1-3.3 reported by syv-ai on a
single-GPU heavily-patched stack (int4 lm_head/drafter, FlashAttention,
captured FULL graphs).

## Why it loses here

The 8-token verify forward through Marlin W4A16 + the auto-downgraded
PIECEWISE graphs (FULL_AND_PIECEWISE unsupported with spec-decode on
FlashInfer backend) costs ~3x a single-token step (~41.5 ms vs 13.2 ms);
2.23x acceptance does not pay for it. syv-ai's wins come from their patched
stack (split-KV verify attention, sort-free small-k sampler, FLASH_ATTN with
captured graphs) that we deliberately did not adopt.

## Notes for a future retry

- Try --attention-backend FLASH_ATTN + bf16 KV (their CTX=fast shape) so
  FULL graph capture works; costs context headroom (needs ~150k cap at 24 GB)
- Smaller num_speculative_tokens (3-4) cuts verify cost but acceptance/step
  drops proportionally — unlikely to beat 75.5 given the per-step premium
- Upstream: revisit when DFlash2 ships in a vLLM release with V2-runner
  improvements (PR #52816 merged 2026-08-21)

## Round 2 (2026-08-23, ab2_*): FLASH_ATTN + bf16 KV -> FLIPS POSITIVE

Recipe replicated from syv-ai (CTX=fast): `--attention-backend FLASH_ATTN
--kv-cache-dtype bfloat16` + drafter, greedy-pinned bench.

| config | ctx | c1 gen | vs base | accept/step |
|---|---:|---:|---:|---:|
| phase0 baseline (temp0) | 262k | 76.9 | - | - |
| round 1 (fp8+FlashInfer+PIECEWISE) | 192k | 53.7 | -29% | 2.23 |
| **A flash128** | 128k | **102.4 ±4.4** | **+33%** | 2.25 |
| **B syv64 (exact recipe)** | 64k | **106.4 ±2.0** | **+38%** | 2.20 |

Findings:
- Acceptance IDENTICAL fp8 vs bf16 (2.25 vs 2.23) - the round-1 loss was NOT
  fp8; it was PIECEWISE-eager verify (launch-bound). FULL capture halves step
  time (~41ms -> ~22ms).
- B lands inside syv-ai's published range (118-133 on one card) despite our
  TP2 allreduce tax. Their recipe confirmed on our stack.
- bf16 ceiling: pool ~6.13 GiB fits 5.54 GiB needed at 131072 tokens; >136k no.

## Round 3 (ab3): fp8 KV + FLASH_ATTN + 262k -> IMPOSSIBLE on Ampere

Engine rejects at init:
  FLASH_ATTN invalid: 'FP8 KV cache requires FA3 on SM90 or FA4 on SM100'
fp8 KV forces FlashInfer; FlashInfer refuses FULL capture with spec decode.
So on SM86: big-context (fp8) and captured-fast (bf16) are mutually exclusive.
Full engine log: ab3_C_engine.log.

## Opt-in profile validation (optin_*, 2026-08-23)

compose.dflash.yml (= variant A recipe) under the FULL sweep, temp0-pinned,
survived cleanly (incl. 32k prefills, c16):

| test | baseline H | opt-in profile | delta |
|---|---:|---:|---|
| tg256 c1 | 75.5 | 107.5 ±9.9 | **+42%** |
| tg256 c4 total | 71.1 | 84.2 ±1.0 | **+18%** |
| tg256 c8 total | 71.2 | 71.8 | flat |
| tg256 c16 total | 71.6 | 67.5 | -6% |
| pp8192 c1 | 2416 | 2571 | +6% |
| TTFR c1 | 3237 ms | 3087 ms | -5% |

accept/step 2.31 over the whole sweep. Wins exactly where agentic use lives
(c1-c4); concedes only at c16 (bench-only on this box). ADOPTED AS OPT-IN via
compose.dflash.yml; default remains the 262k baseline.

## Decision matrix

| option | ctx | c1 decode |
|---|---:|---:|
| A (recommended default) | 128k | ~102 t/s (+33%) |
| B | 64k | ~106 t/s (+38%) |
| baseline (live) | 262k | ~77 t/s |

## Restore check

After revert: tg256 c1 = 76.51 ±0.05 (restore_check.md), 76.87 temp0
(ab2_phase0_baseline.md) - baseline intact.
