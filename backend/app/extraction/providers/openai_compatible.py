import json
from typing import Any

import httpx

from backend.app.extraction.providers.base import LLMProvider


class OpenAICompatibleProvider(LLMProvider):
    def __init__(self, name: str, base_url: str, api_key: str, model: str, timeout: float = 90.0) -> None:
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def complete_json(self, prompt: str) -> dict[str, Any]:
        return self._chat_json(prompt)

    def _chat_json(self, content: Any, timeout: float | None = None) -> dict[str, Any]:
        response = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": content}],
                "response_format": {"type": "json_object"},
                "temperature": 0,
            },
            timeout=timeout or self.timeout,
        )
        response.raise_for_status()
        message_content = response.json()["choices"][0]["message"]["content"]
        return _parse_json(message_content)


def _parse_json(content: str) -> dict[str, Any]:
    try:
        value = json.loads(content)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("LLM returned invalid JSON.") from exc
    if not isinstance(value, dict):
        raise ValueError("LLM response must be a JSON object.")
    return value
