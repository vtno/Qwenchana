#!/usr/bin/env bash
# Point Claude Code at our LiteLLM gateway. Claude Code speaks the Anthropic
# Messages API (/v1/messages); the "-ant" model entry on the gateway is an
# anthropic passthrough straight to vLLM's native /v1/messages implementation,
# which handles Claude Code's mid-conversation system messages natively (the
# OpenAI-compatible entries translate via the Responses API, which the Qwen
# chat template rejects them for).
#
# Requires: LITELLM_BASE_URL and LITELLM_API_KEY in the environment
# (e.g. export LITELLM_BASE_URL=http://localhost:4000  LITELLM_API_KEY=<master key>).
# Add this line to your shell profile to apply everywhere
# (<repo> = wherever you cloned this repo):
#   source <repo>/assets/claude-code-env.sh
set -euo pipefail

: "${LITELLM_BASE_URL:?set LITELLM_BASE_URL, e.g. http://localhost:4000}"
: "${LITELLM_API_KEY:?set LITELLM_API_KEY to the LiteLLM master key}"

export ANTHROPIC_BASE_URL="${LITELLM_BASE_URL}"
export ANTHROPIC_AUTH_TOKEN="${LITELLM_API_KEY}"
export ANTHROPIC_MODEL="${ANTHROPIC_MODEL:-qwen4-35b-a3b-ant}"
export ANTHROPIC_SMALL_FAST_MODEL="${ANTHROPIC_SMALL_FAST_MODEL:-qwen4-35b-a3b-ant}"
# Map every model CLASS (opus/sonnet/haiku/fable) onto the backend so
# class-based resolution - including the auto-mode permission classifier,
# which probes "Sonnet 5" - stays on this gateway instead of falling back
# to Anthropic defaults.
export ANTHROPIC_DEFAULT_OPUS_MODEL="${ANTHROPIC_DEFAULT_OPUS_MODEL:-qwen4-35b-a3b-ant}"
export ANTHROPIC_DEFAULT_SONNET_MODEL="${ANTHROPIC_DEFAULT_SONNET_MODEL:-qwen4-35b-a3b-ant}"
export ANTHROPIC_DEFAULT_HAIKU_MODEL="${ANTHROPIC_DEFAULT_HAIKU_MODEL:-qwen4-35b-a3b-ant}"
export ANTHROPIC_DEFAULT_FABLE_MODEL="${ANTHROPIC_DEFAULT_FABLE_MODEL:-qwen4-35b-a3b-ant}"
# Match vLLM --max-model-len / OpenCode context (491k).
export CLAUDE_CODE_AUTO_COMPACT_WINDOW="${CLAUDE_CODE_AUTO_COMPACT_WINDOW:-491520}"
# Suppress pre-release capability fields Claude Code would otherwise send.
export CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS="${CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS:-1}"
