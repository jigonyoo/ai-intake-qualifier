"""Optional OpenAI backend.

The pipeline runs fully offline by default (deterministic rules). When you want
LLM-quality classification/summaries, set OPENAI_API_KEY and pass mode="openai".
openai is imported lazily so the offline path needs nothing installed.
"""
from __future__ import annotations

import json
import os
from typing import Any


class LLMUnavailable(RuntimeError):
    pass


def available() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY"))


def complete_json(system: str, user: str, *, model: str = "gpt-4o-mini",
                  temperature: float = 0.0) -> dict[str, Any]:
    """Call OpenAI in JSON mode and return the parsed object.

    Raises LLMUnavailable if the key or the library is missing, so callers can
    fall back to the offline rules cleanly.
    """
    if not available():
        raise LLMUnavailable("OPENAI_API_KEY is not set")
    try:
        from openai import OpenAI  # lazy import
    except Exception as e:  # pragma: no cover - depends on env
        raise LLMUnavailable(f"openai library not installed: {e}")

    client = OpenAI()
    resp = client.chat.completions.create(
        model=model,
        temperature=temperature,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    content = resp.choices[0].message.content or "{}"
    return json.loads(content)
