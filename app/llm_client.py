from __future__ import annotations

import json
import os

import httpx

NEBIUS_API_BASE = os.getenv("NEBIUS_API_BASE", "https://api.studio.nebius.com/v1")
NEBIUS_MODEL = os.getenv("NEBIUS_MODEL", "meta-llama/Meta-Llama-3.1-70B-Instruct")


class LLMClientError(Exception):
    pass


async def call_llm(system_prompt: str, user_prompt: str) -> dict:
    api_key = os.getenv("NEBIUS_API_KEY")
    if not api_key:
        raise LLMClientError("NEBIUS_API_KEY environment variable not set")

    payload = {
        "model": NEBIUS_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 900,
        "response_format": {"type": "json_object"},
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{NEBIUS_API_BASE}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()

    raw = response.json()["choices"][0]["message"]["content"].strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LLMClientError("LLM returned invalid JSON") from exc

    for key in ("summary", "technologies", "structure"):
        if key not in parsed:
            raise LLMClientError(f"LLM response missing field: {key}")

    return parsed
