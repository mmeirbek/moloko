"""A minimal OpenAI-compatible chat client for evals (free platforms work: Groq, OpenRouter,
Gemini's OpenAI endpoint). Configured only by environment, never by committed values:

  EVAL_BASE_URL   e.g. https://api.groq.com/openai/v1
  EVAL_API_KEY    the key (never printed)
  EVAL_MODEL      the model under test
  EVAL_JUDGE_MODEL  the grading model (defaults to EVAL_MODEL)
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

import httpx


@dataclass
class Call:
    text: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if not value:
        raise SystemExit(f"Set {name} (see evals/README.md).")
    return value


async def chat(
    client: httpx.AsyncClient,
    model: str,
    system: str | None,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.7,
    max_tokens: int = 800,
) -> Call:
    body: dict[str, Any] = {
        "model": model,
        "messages": ([{"role": "system", "content": system}] if system else []) + messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        body["tools"] = tools
    response = await client.post(
        env("EVAL_BASE_URL").rstrip("/") + "/chat/completions",
        json=body,
        headers={"Authorization": f"Bearer {env('EVAL_API_KEY')}"},
        timeout=120,
    )
    response.raise_for_status()
    data = response.json()
    message = data["choices"][0]["message"]
    usage = data.get("usage") or {}
    return Call(
        text=message.get("content") or "",
        tool_calls=message.get("tool_calls") or [],
        input_tokens=int(usage.get("prompt_tokens") or 0),
        output_tokens=int(usage.get("completion_tokens") or 0),
    )
