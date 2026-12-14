from backend.app.config import Settings, get_settings
from backend.app.extraction.providers.base import LLMProvider


def _create(name: str, settings: Settings) -> LLMProvider:
    normalized = name.strip().lower()
    if normalized == "mock":
        from backend.app.extraction.providers.mock import MockProvider

        return MockProvider()
    if normalized == "deepseek":
        from backend.app.extraction.providers.deepseek import create

        return create(settings)
    if normalized == "groq":
        from backend.app.extraction.providers.groq import create

        return create(settings)
    if normalized == "ollama":
        from backend.app.extraction.providers.ollama import create

        return create(settings)
    raise ValueError(f"Unknown LLM provider: {name}")


class ProviderChain(LLMProvider):
    name = "chain"

    def __init__(self, providers: list[LLMProvider]) -> None:
        self.providers = providers

    def complete_json(self, prompt: str) -> dict:
        errors: list[str] = []
        for provider in self.providers:
            try:
                return provider.complete_json(prompt)
            except Exception as exc:
                errors.append(f"{provider.name}: {exc}")
        raise RuntimeError("All configured LLM providers failed: " + "; ".join(errors))


def get_provider(settings: Settings | None = None) -> LLMProvider:
    settings = settings or get_settings()
    names = [settings.llm_provider, *settings.fallback_providers]
    providers: list[LLMProvider] = []
    errors: list[str] = []
    for name in dict.fromkeys(names):
        try:
            providers.append(_create(name, settings))
        except ValueError as exc:
            errors.append(str(exc))
    if not providers:
        raise RuntimeError("No LLM provider could be configured: " + "; ".join(errors))
    return providers[0] if len(providers) == 1 else ProviderChain(providers)