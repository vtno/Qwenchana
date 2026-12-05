# Qwenchana

> *Qwenchana* plays on Korean *괜찮아* (*gwaenchanha*) — "it's okay": even if
> you have old GPUs.

Qwenchana is a turnkey **Qwen4-35B-A3B** serving setup specifically for an inference server with **2x RTX 3090**.

Omakase-style one-command LLM serving solution built for Claude Code & OpenCode:

- `Tech2wild/Qwen4-35B-A3B-W4A16-FP8PLE` (INT4 W4A16 G32 experts + official FP8 n-gram/PLE table + BF16 dense/vision, **491k context**, FP8 KV) on **2x RTX 3090**
- **Tier 4 default:** vLLM (`vllm/vllm-openai:qwen4`) + **DFlash2** speculative decoding (`RadixArk/Qwen4-35B-A3B-Dflash2`, `k=7`)
- LiteLLM gateway (auth, rate limits, budgets)
- Claude Code / OpenCode client configs

```
client (claude / opencode / any OpenAI client)
        │  http://localhost:4000
        ▼
LiteLLM gateway ── Postgres (keys/budgets) + Redis (rate limits)
        │  http://vllm:8000
        ▼
vLLM serve (TP2, NVLink, W4A16 + FP8 PLE offload, FP8 KV, 491k ctx, DFlash2 k=7)
```

## Quick start

Requirements: 2x RTX 3090 (24GB, NVLink recommended), NVIDIA driver ≥ 580, Docker + nvidia-container-toolkit, NVMe storage for the disk-offloaded FP8 PLE table.

```bash
./qcn    # downloads weights (~46 GB) + DFlash2 drafter (~0.8 GB) if missing,
         # creates litellm/.env (prompts for master key / UI credentials),
         # starts the Tier 4 stack, waits for vLLM to be healthy
```

Connect a client:

```bash
./qcn install opencode   # merge the provider into your existing opencode config
./qcn run claude         # or: launch a client now (env injected, nothing written)
./qcn run opencode
```

One-liner (no clone) — `run` / `install` from remote (fetched to temp, cleaned up after):

```bash
curl -fsSL https://raw.githubusercontent.com/vtno/Qwenchana/main/run.sh | bash -s -- run claude
curl -fsSL https://raw.githubusercontent.com/vtno/Qwenchana/main/run.sh | bash -s -- install opencode
```

`install opencode` extends your existing config, never overrides it
(opencode's previous config is kept as `opencode.json.bak`). `run` just
execs the client in a configured shell.

Manual alternative (no config files touched at all):

```bash
export LITELLM_BASE_URL=http://localhost:4000
export LITELLM_API_KEY=<printed by ./qcn>
OPENCODE_CONFIG=assets/opencode.json opencode    # or:
source assets/claude-code-env.sh && claude
```

Any OpenAI-compatible client also works directly against `http://localhost:8000/v1`.
Disable thinking per request with `"chat_template_kwargs": {"enable_thinking": false}` (or `"reasoning_effort": "none"`).

<details>
<summary>Manual setup</summary>

```bash
hf download Tech2wild/Qwen4-35B-A3B-W4A16-FP8PLE --local-dir models-qwen4-w4a16
hf download RadixArk/Qwen4-35B-A3B-Dflash2 --local-dir models-qwen4-dflash2
cp litellm/.env.example litellm/.env
docker compose up -d --build
```

Without an NVLink bridge between the two 3090s, replace `NCCL_P2P_LEVEL: NVL` in
`docker-compose.yml` with `NCCL_P2P_DISABLE: "1"` and `NCCL_CUMEM_ENABLE: "0"`.

</details>

## Usage

Harness configs via [`assets/`](assets/) (env-var driven, no secrets in the files) — see [`assets/README.md`](assets/README.md).

### OpenCode

```bash
./qcn install opencode   # merge the gateway provider into your existing config (extends, never overrides)
./qcn run opencode       # or launch now (env injected, nothing written)
# zero-config: OPENCODE_CONFIG=assets/opencode.json opencode
```

### Claude Code

```bash
./qcn run claude         # launch now (env injected, nothing written)
# zero-config: source assets/claude-code-env.sh && claude
```

Routed to the `-ant` gateway alias (Anthropic passthrough to vLLM's native `/v1/messages`).

### Manual wiring

```bash
# OpenAI route — OpenCode, any OpenAI client (via /v1/chat/completions)
curl http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer $LITELLM_API_KEY" \
  -d '{"model":"qwen4-35b-a3b","messages":[{"role":"user","content":"hi"}]}'

# Anthropic route — Claude Code (via /v1/messages, native)
ANTHROPIC_BASE_URL=http://localhost:4000 ANTHROPIC_AUTH_TOKEN=$LITELLM_API_KEY \
  claude --model qwen4-35b-a3b-ant
```

## Technical Specification

### vLLM (Tier 4: DFlash2 + FP8 KV)

Pinned `vllm/vllm-openai:qwen4` digest (`sha256:63a160da...`, commit `f247de72`) with `VLLM_USE_RUST_FRONTEND=0` (required for native `/v1/messages` in Claude Code) and:

```
--trust-remote-code --tensor-parallel-size 2 --disable-custom-all-reduce
--engram-config.disk_offload true --max-model-len 491520 --gpu-memory-utilization 0.94
--limit-mm-per-prompt '{"image":4,"video":0}'
--enable-auto-tool-choice --tool-call-parser qwen4 --reasoning-parser qwen4
--kv-cache-dtype fp8 --block-size 2304
--speculative-config '{"method":"dflash","model":"/models/qwen4-dflash2","num_speculative_tokens":7,"kv_cache_dtype":"bfloat16"}'
```

- **Local patches:**
  - [`patches/qwen4-dflash2-taps.patch`](patches/qwen4-dflash2-taps.patch) — 2-file Qwen4 aux hidden-state taps + `dflash` whitelist, baked into the image at build time by [`Dockerfile.vllm`](Dockerfile.vllm).
  - [`patches/qwen4-lm-head-lora.patch`](patches/qwen4-lm-head-lora.patch) — load-time merge of [`LPFchan/Qwen4-35B-A3B-Multilingual-Fix-LoRA`](https://huggingface.co/LPFchan/Qwen4-35B-A3B-Multilingual-Fix-LoRA) (14.5 MB rank-29 BF16 LoRA on `lm_head.weight` eliminating Hanzi/cross-script leakage across 60+ languages with zero runtime overhead and full DFlash2 + CUDA graph compatibility; controlled by `QWEN4_LM_HEAD_LORA`).
- **Optional stock MTP=1 profile:** `./qcn --mtp` (uses [`compose.mtp.yml`](compose.mtp.yml) — no drafter, slightly faster on pure prose).

### Gateway

- Config in `litellm/.env` (template: [`litellm/.env.example`](litellm/.env.example)), rendered at container start. Apply changes: `docker compose up -d litellm --force-recreate`.
- Admin UI: http://localhost:4000/ui
- Model aliases: `qwen4-35b-a3b` (no thinking) + `-low`/`-high`/`-xhigh` reasoning-effort variants (Qwen4 supports `off`/`low`/`high`/`xhigh`; `-mid` maps to `high`) + `-ant` (Anthropic Messages API passthrough to vLLM's native `/v1/messages`).
- `:8000` is bound to `127.0.0.1` (vLLM has no auth) — the gateway is the auth boundary.

### Performance (2x RTX 3090 + NVLink `NV4`)

Measured on this stack ([`bench/qwen4-35b-a3b/`](bench/qwen4-35b-a3b/)):

| Workload | Qwen4-35B-A3B Tier 4 (491k, FP8 KV + DFlash2) | Previous Qwen3.8-27B default (262k) |
| --- | --- | --- |
| **Code c1 (sampled / greedy)** | **317.8 / 345.2 tok/s** (AL 4.31 / 4.61) | ~75.5 tok/s (~107 w/ DFlash2 @ 128k) |
| **Prose c1 (sampled / greedy)** | **153.8 / 155.9 tok/s** (AL 2.10 / 2.07) | ~75.5 tok/s |
| **Code c4 (aggregate)** | **686.0 tok/s** (177–207/stream) | ~576 tok/s @ c8 (~72/stream) |
| **Prose c4 (aggregate)** | **372.4 tok/s** (96–101/stream) | — |
| **Prefill TTFT (9.1K tok)** | **1.32–1.36 s** (~6,800 tok/s) | ~2,400 tok/s |
| **KV cache pool** | **612,976 tokens** (~21.4 GiB/GPU) | — |

Historical Qwen 3.8-27B benchmarks are archived under [`bench/qwen3.8-27b/`](bench/qwen3.8-27b/).

## Caveats

- **Driver 580 + CUDA 13.2 image:** `docker-compose.yml` sets `NVIDIA_DISABLE_REQUIRE=true` so the CUDA 13.2 `vllm/vllm-openai:qwen4` image runs on GeForce driver 580 (CUDA 13.0 API).
- **First boot:** ~6–7 min for Triton JIT + FULL DFlash2 CUDA graph capture; subsequent warm boots take ~2.5 min (cached in the `vllm_cache` and `vllm_triton` Docker volumes).
- **Weights (~46 GB + ~0.8 GB drafter):** stored in `models-qwen4-w4a16/` and `models-qwen4-dflash2/` (mounted read-only, never baked into the image).
