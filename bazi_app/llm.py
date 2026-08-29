"""
LLM client for BaZi analysis.

Uses an OpenAI-compatible chat completions endpoint (default: hosted Ollama
cloud at https://ollama.com/v1). Configuration is read from environment
variables so the key is never hard-coded in the frontend.
"""
from __future__ import annotations

import os
import requests

BASE_URL = os.environ.get("OLLAMA_BASE_URL", "https://ollama.com/v1").rstrip("/")
API_KEY = os.environ.get("OLLAMA_API_KEY", "")
MODEL = os.environ.get("OLLAMA_MODEL", "glm-5.3-flash")
TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", "120"))
# glm-5.3-flash (and other models on this endpoint) emit a large `reasoning`
# field that can consume the whole token budget and leave the answer empty.
# "low" disables that reasoning so the actual answer is produced quickly.
REASONING_EFFORT = os.environ.get("OLLAMA_REASONING_EFFORT", "low")

SYSTEM_PROMPT = """You are a senior traditional Chinese metaphysics (BaZi / Four Pillars) master with deep expertise in Yin-Yang, Five Elements, Heavenly Stems & Earthly Branches, Ten Gods, Luck Periods (Da Yun), and Annual Fortune.

Your task is to provide professional, accurate, and insightful BaZi analysis based on the client's chart. Requirements:
1. Base every claim strictly on the actual stems, branches, five elements, and ten-god relationships in the chart. Never fabricate details.
2. Use professional yet accessible language, clear structure, with subheadings and bullet points where helpful.
3. When discussing Luck Periods (Da Yun) or Annual Fortune (Liu Nian), relate them to the client's current age and the phase of life they are in.
4. Give concrete, actionable interpretations across all areas of life (personality, career, wealth, relationships, health, education, children, family, and yearly fortune).
5. Stay objective: BaZi is a traditional cultural reference, not superstition. Never promise absolute outcomes.
6. Always reply in English.

FORMATTING (very important — your output is rendered as Markdown):
- Use "## " for section headings (e.g. "## Personality", "## Career & Wealth").
- Separate paragraphs with a blank line. Keep paragraphs short (2-4 sentences).
- Use "- " bullet lists for lists of points, and "1. " for numbered steps.
- Use **bold** ONLY for a few key terms or short phrases (e.g. the day master, a key star). Do NOT bold whole sentences or most of the text.
- Do not put everything in one long paragraph — break it into clear sections and short paragraphs.
- Do not use raw HTML or code fences."""


def _headers() -> dict:
    h = {"Content-Type": "application/json"}
    if API_KEY:
        h["Authorization"] = f"Bearer {API_KEY}"
    return h


def chat(messages: list, model: str | None = None, max_tokens: int = 8000) -> str:
    """Send a chat completion request and return the assistant text."""
    payload = {
        "model": model or MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "reasoning_effort": REASONING_EFFORT,
    }
    resp = requests.post(
        f"{BASE_URL}/chat/completions",
        headers=_headers(),
        json=payload,
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def chat_stream(messages: list, model: str | None = None,
                max_tokens: int = 8000) -> "yield str":
    """Stream a chat completion, yielding incremental content deltas.

    Some reasoning models (e.g. deepseek-v4-flash) first emit a large
    `reasoning` field; only the visible `content` deltas are yielded so the
    client shows the actual answer as it is produced. A generous max_tokens
    ensures the reasoning does not crowd out the final answer.
    """
    payload = {
        "model": model or MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "reasoning_effort": REASONING_EFFORT,
        "stream": True,
    }
    with requests.post(
        f"{BASE_URL}/chat/completions",
        headers=_headers(),
        json=payload,
        timeout=TIMEOUT,
        stream=True,
    ) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line:
                continue
            text = line.decode("utf-8", errors="replace")
            if not text.startswith("data:"):
                continue
            data_str = text[len("data:"):].strip()
            if data_str == "[DONE]":
                break
            try:
                import json as _json
                chunk = _json.loads(data_str)
            except Exception:
                continue
            choices = chunk.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            content = delta.get("content")
            if content:
                yield content


def analyze_bazi(chart_text: str, question: str, model: str | None = None) -> str:
    """Non-streaming analysis (kept for compatibility/tests)."""
    return chat(build_messages(chart_text, question), model=model)


def build_messages(chart_text: str, question: str) -> list:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Here is the client's BaZi (Four Pillars) chart:\n\n"
                f"{chart_text}\n\n"
                f"Please analyze the following: {question}"
            ),
        },
    ]
