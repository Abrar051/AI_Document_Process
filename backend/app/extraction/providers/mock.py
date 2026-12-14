from typing import Any

from backend.app.extraction.providers.base import LLMProvider


class MockProvider(LLMProvider):
    name = "mock"

    def complete_json(self, prompt: str) -> dict[str, Any]:
        # Offline-safe by design: unknown content stays unknown rather than being fabricated.
        return {"invoice": {}}