import json
from typing import Any

import httpx

from backend.app.config import Settings
from backend.app.extraction.providers.base import LLMProvider


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, base_url: str, model: str, api_key: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key

    def complete_json(self, prompt: str) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else None
        response = httpx.post(
            f"{self.base_url}/api/chat",
            headers=headers,
            json={"model": self.model, "messages": [{"role": "user", "content": prompt}], "format": "json", "stream": False, "options": {"temperature": 0}},
            timeout=180.0,
        )
        response.raise_for_status()
        value = json.loads(response.json()["message"]["content"])
        if not isinstance(value, dict):
            raise ValueError("Ollama response must be a JSON object.")
        return value


def create(settings: Settings) -> OllamaProvider:
    return OllamaProvider(settings.ollama_base_url, settings.ollama_model, settings.ollama_api_key)