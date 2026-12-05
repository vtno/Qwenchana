#!/usr/bin/env python3
"""Speculative-decoding A/B: prose vs code, sampled vs greedy, 1 and 4 streams (stdlib only).

usage: ab_spec.py ROOT_URL MODEL LABEL OUT.json      ROOT_URL has no /v1, e.g. http://127.0.0.1:8017

This is the client behind the tier tables (results/ab_*.json):
  - thinking off (reasoning_effort "none"), 512 tokens out, stops at EOS
  - sampled = temperature 0.7 / top_p 0.8 / top_k 20 / presence_penalty 1.5 (Qwen's non-thinking settings)
  - greedy = temperature 0, presence_penalty 0
  - prose prompt = a GPU-history essay; code prompt = an LRU cache class with pytest tests
  - every prompt starts with a random run id, so the prefix cache never helps
  - decode tok/s = (completion_tokens - 1) / (last token time - first token time)
  - C4 = 4 requests at once; aggregate = all tokens / wall time
  - AL (acceptance length) = 1 + accepted / drafts, read from the server's /metrics per section
  - TTFT on a 41-token, ~2.3K-token and ~9.1K-token prompt (passages from texts.py)
"""
import json
import os
import re
import statistics
import sys
import threading
import time
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from texts import PASSAGES  # noqa: E402

ROOT, MODEL, LABEL, OUT = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3], sys.argv[4]

PROSE = ("Write a detailed, multi-section technical essay (at least 1500 words) on the history of "
         "the GPU, from fixed-function graphics pipelines to modern AI accelerators. Use headings.")
CODE = ("Write a Python LRU cache class (O(1) get and put, using a dict plus a doubly linked list) "
        "with type hints and docstrings, then a set of pytest unit tests for it.")
GREEDY = {"temperature": 0.0, "presence_penalty": 0.0}


def stream_chat(messages, max_tokens=512, effort="none", extra=None):
    body = {"model": MODEL, "messages": messages, "max_tokens": max_tokens, "stream": True,
            "stream_options": {"include_usage": True},
            "temperature": 0.7, "top_p": 0.8, "top_k": 20, "presence_penalty": 1.5,
            "reasoning_effort": effort}
    if extra:
        body.update(extra)
    req = urllib.request.Request(ROOT + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    t_first = t_last = None
    usage = None
    with urllib.request.urlopen(req, timeout=900) as r:
        for raw in r:
            line = raw.decode().strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            ev = json.loads(data)
            if ev.get("usage"):
                usage = ev["usage"]
            for ch in ev.get("choices", []):
                d = ch.get("delta", {})
                if (d.get("content") or "") or (d.get("reasoning_content") or d.get("reasoning") or ""):
                    now = time.perf_counter()
                    if t_first is None:
                        t_first = now
                    t_last = now
    n = (usage or {}).get("completion_tokens", 0)
    ttft = (t_first - t0) if t_first else None
    decode = (n - 1) / (t_last - t_first) if (t_first and t_last and t_last > t_first and n > 1) else None
    return {"ttft_s": ttft, "completion_tokens": n, "prompt_tokens": (usage or {}).get("prompt_tokens"),
            "decode_tok_s": decode}


def counters():
    try:
        txt = urllib.request.urlopen(ROOT + "/metrics", timeout=10).read().decode()
    except Exception:
        return None

    def get(name):
        m = re.search(r"^%s\{[^}]*\} ([0-9.eE+]+)$" % re.escape(name), txt, re.M)
        return float(m.group(1)) if m else 0.0
    return {k: get("vllm:spec_decode_num_%s_total" % k) for k in ("drafts", "draft_tokens", "accepted_tokens")}


def with_al(fn):
    c0 = counters()
    r = fn()
    c1 = counters()
    if c0 and c1 and c1["drafts"] > c0["drafts"]:
        d = c1["drafts"] - c0["drafts"]
        a = c1["accepted_tokens"] - c0["accepted_tokens"]
        r["al"] = round(1 + a / d, 3)
        r["accept_rate"] = round(a / max(1, c1["draft_tokens"] - c0["draft_tokens"]), 3)
    return r


def tag(p):
    return f"[{uuid.uuid4().hex[:8]}] " + p


def c1(prompt, extra=None, n=3):
    runs = [stream_chat([{"role": "user", "content": tag(prompt)}], 512, extra=extra) for _ in range(n)]
    tps = [r["decode_tok_s"] for r in runs if r["decode_tok_s"]]
    return {"decode_tok_s": round(statistics.mean(tps), 2), "runs": [round(x, 1) for x in tps],
            "tokens": [r["completion_tokens"] for r in runs]}


def c4(prompt, extra=None):
    res = [None] * 4

    def run(i):
        res[i] = stream_chat([{"role": "user", "content": tag(prompt) + f" (Variant {i})"}], 512, extra=extra)
    t0 = time.perf_counter()
    th = [threading.Thread(target=run, args=(i,)) for i in range(4)]
    [t.start() for t in th]
    [t.join() for t in th]
    wall = time.perf_counter() - t0
    tot = sum(r["completion_tokens"] for r in res)
    return {"aggregate_tok_s": round(tot / wall, 1), "tokens": tot,
            "per_stream": [round(r["decode_tok_s"] or 0, 1) for r in res]}


def ttft(prompt):
    r = stream_chat([{"role": "user", "content": tag(prompt)}], 32)
    return {"prompt_tokens": r["prompt_tokens"], "ttft_s": round(r["ttft_s"], 3)}


def main():
    out = {"label": LABEL, "root": ROOT, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    stream_chat([{"role": "user", "content": "Say hi."}], 16)
    stream_chat([{"role": "user", "content": tag("Write one line of Python.")}], 32)
    out["prose_c1"] = with_al(lambda: c1(PROSE))
    out["code_c1"] = with_al(lambda: c1(CODE))
    out["prose_c1_greedy"] = with_al(lambda: c1(PROSE, GREEDY, 2))
    out["code_c1_greedy"] = with_al(lambda: c1(CODE, GREEDY, 2))
    out["prose_c4"] = with_al(lambda: c4(PROSE))
    out["code_c4"] = with_al(lambda: c4(CODE))
    base = PASSAGES["prose"] + "\n\n" + PASSAGES["code"] + "\n\n" + PASSAGES["math"] + "\n\n"
    out["ttft_short"] = ttft("In one sentence, what is NVLink?")
    out["ttft_2k"] = ttft(base * 4 + "Summarize the text above in two sentences.")
    out["ttft_9k"] = [ttft(base * 16 + "Summarize the text above in two sentences.") for _ in range(2)]
    json.dump(out, open(OUT, "w"), indent=1)
    brief = {k: ({kk: vv for kk, vv in v.items() if kk in ("decode_tok_s", "aggregate_tok_s", "al", "ttft_s")}
                 if isinstance(v, dict) else v) for k, v in out.items() if k not in ("root", "time")}
    print(json.dumps(brief))


if __name__ == "__main__":
    main()
