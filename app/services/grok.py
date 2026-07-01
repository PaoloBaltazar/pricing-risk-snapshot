import json
import re
from typing import Any

import httpx

from app.config import settings


class GrokError(Exception):
    pass


def _load_prompt(name: str, **kwargs: str) -> str:
    path = settings.prompts_dir / name
    text = path.read_text(encoding="utf-8")
    for key, value in kwargs.items():
        text = text.replace(f"{{{key}}}", value)
    return text


def _extract_json(content: str) -> dict[str, Any]:
    content = content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)

    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            return json.loads(match.group())
        raise GrokError(f"Failed to parse Grok JSON response: {exc}") from exc


async def _chat_completion(prompt: str, *, retries: int = 2) -> str:
    if not settings.grok_api_key:
        raise GrokError("GROK_API_KEY is not configured")

    url = f"{settings.grok_base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": settings.grok_model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {settings.grok_api_key}",
        "Content-Type": "application/json",
    }

    last_error: Exception | None = None
    for attempt in range(retries + 1):
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            if response.status_code != 200:
                raise GrokError(
                    f"Grok API error {response.status_code}: {response.text[:500]}"
                )
            data = response.json()

        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            last_error = GrokError(f"Unexpected Grok response shape: {data}")
            if attempt < retries:
                continue
            raise last_error from exc

    raise last_error or GrokError("Grok request failed")


async def research_company(
    company_input: str, seed: dict[str, Any] | None = None
) -> dict[str, Any]:
    seed_awards = json.dumps(
        (seed or {}).get("recent_awards") or [], indent=2
    )
    prompt = _load_prompt(
        "research_prompt.txt",
        COMPANY_INPUT=company_input,
        SEED_AWARDS_JSON=seed_awards,
    )
    content = await _chat_completion(prompt)
    return _extract_json(content)


async def generate_snapshot(validated_research: dict[str, Any]) -> dict[str, Any]:
    research_json = json.dumps(validated_research, indent=2)
    prompt = _load_prompt(
        "generation_prompt.txt",
        VALIDATED_RESEARCH_JSON=research_json,
    )
    last_exc: Exception | None = None
    for _ in range(3):
        try:
            content = await _chat_completion(prompt)
            return _extract_json(content)
        except GrokError as exc:
            last_exc = exc
    raise last_exc or GrokError("Generation failed after retries")
