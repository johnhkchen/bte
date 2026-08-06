"""Thin LLM wrapper for BTE.

Direct Anthropic API usage with structured output extraction via Pydantic.
No framework dependencies. Own every layer.
"""

from __future__ import annotations

import json
import os
from typing import Any

import anthropic
from pydantic import BaseModel

DEFAULT_MODEL = "claude-sonnet-4-5-20250929"
MAX_TOKENS = 8192


def get_client() -> anthropic.Anthropic:
    """Get an Anthropic client. Expects ANTHROPIC_API_KEY in env."""
    return anthropic.Anthropic()


def complete(
    prompt: str,
    *,
    system: str | None = None,
    model: str = DEFAULT_MODEL,
    max_tokens: int = MAX_TOKENS,
    temperature: float = 0.0,
) -> str:
    """Simple text completion. Returns the assistant's response text."""
    client = get_client()
    messages = [{"role": "user", "content": prompt}]
    kwargs: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": messages,
        "temperature": temperature,
    }
    if system:
        kwargs["system"] = system
    response = client.messages.create(**kwargs)
    return response.content[0].text


def extract[T: BaseModel](
    prompt: str,
    model_class: type[T],
    *,
    system: str | None = None,
    model: str = DEFAULT_MODEL,
    max_tokens: int = MAX_TOKENS,
) -> T:
    """Complete and parse the response into a Pydantic model.

    Instructs the LLM to respond with JSON matching the model's schema,
    then validates and returns the parsed model.
    """
    schema = json.dumps(model_class.model_json_schema(), indent=2)
    full_system = (system or "") + (
        f"\n\nRespond with a single JSON object matching this schema. "
        f"No markdown fences, no extra text.\n\n{schema}"
    )
    raw = complete(prompt, system=full_system.strip(), model=model, max_tokens=max_tokens)
    # Strip markdown fences if the model adds them despite instructions
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text[3:]
    if text.endswith("```"):
        text = text[: -3]
    return model_class.model_validate_json(text.strip())
