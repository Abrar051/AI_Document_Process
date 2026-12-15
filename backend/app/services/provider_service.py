from dataclasses import dataclass, field
from typing import Callable

from backend.app.config import Settings
from backend.app.db.provider_settings_repository import ProviderSettingsRepository
from backend.app.extraction.providers.base import LLMProvider
from backend.app.extraction.providers.deepseek import DeepSeekProvider
from backend.app.extraction.providers.ollama import OllamaProvider
from backend.app.extraction.providers.openai_compatible import OpenAICompatibleProvider
from backend.app.security.crypto import SecretCipher
from backend.app.services.rate_limiter import RateLimiter


class ProviderConfigurationError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    base_url: str
    model: str
    api_key: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class PreparedProvider:
    provider: LLMProvider
    mode: str
    provider_name: str


ProviderFactory = Callable[[ProviderSpec], LLMProvider]


def default_provider_factory(spec: ProviderSpec) -> LLMProvider:
    if spec.name == "ollama":
        return OllamaProvider(spec.base_url, spec.model, api_key=spec.api_key)
    if not spec.api_key:
        raise ProviderConfigurationError(f"An API key is required for {spec.name}.")
    if spec.name == "deepseek":
        return DeepSeekProvider(spec.base_url, spec.api_key, spec.model)
    return OpenAICompatibleProvider(spec.name, spec.base_url, spec.api_key, spec.model)


class UserProviderService:
    def __init__(
        self,
        settings: Settings,
        settings_repository: ProviderSettingsRepository,
        cipher: SecretCipher,
        rate_limiter: RateLimiter,
        factory: ProviderFactory | None = None,
    ) -> None:
        self.settings = settings
        self.settings_repository = settings_repository
        self.cipher = cipher
        self.rate_limiter = rate_limiter
        self.factory: ProviderFactory = factory or default_provider_factory

    def selected_provider_name(self, user_id: str) -> str:
        """Return the provider that would serve this user without reserving quota."""
        document = self.settings_repository.get(user_id) or {}
        mode = document.get("mode") or "builtin"
        if mode == "builtin":
            if not self.settings.deepseek_api_key:
                raise ProviderConfigurationError(
                    "Built-in DeepSeek is not configured. Add your own API key in Provider settings."
                )
            return "deepseek"
        if mode == "own":
            name = document.get("provider")
            if name not in {"deepseek", "groq", "ollama"}:
                raise ProviderConfigurationError("Choose a provider in Provider settings.")
            entry = (document.get("providers") or {}).get(name, {})
            if name in {"deepseek", "groq"} and not entry.get("encrypted_api_key"):
                if name == "deepseek" and self.settings.deepseek_api_key:
                    return "deepseek"
                raise ProviderConfigurationError(f"Add an API key for {name} in Provider settings.")
            return name
        raise ProviderConfigurationError("Provider mode is invalid; re-save Provider settings.")

    def prepare(self, user_id: str) -> PreparedProvider:
        document = self.settings_repository.get(user_id) or {}
        mode = document.get("mode") or "builtin"

        if mode == "builtin":
            return self._prepare_builtin(user_id)
        if mode == "own":
            return self._prepare_own(user_id, document)
        raise ProviderConfigurationError("Provider mode is invalid; re-save Provider settings.")

    def _prepare_builtin(self, user_id: str) -> PreparedProvider:
        if not self.settings.deepseek_api_key:
            raise ProviderConfigurationError(
                "Built-in DeepSeek is not configured. Add your own API key in Provider settings."
            )
        spec = ProviderSpec(
            name="deepseek",
            base_url=self.settings.deepseek_base_url,
            model=self.settings.deepseek_model,
            api_key=self.settings.deepseek_api_key,
        )
        provider = self.factory(spec)
        self.rate_limiter.reserve_builtin(user_id)
        return PreparedProvider(provider=provider, mode="builtin", provider_name="deepseek")

    def _prepare_own(self, user_id: str, document: dict) -> PreparedProvider:
        name = document.get("provider")
        if name not in {"deepseek", "groq", "ollama"}:
            raise ProviderConfigurationError("Choose a provider in Provider settings.")
        entry = (document.get("providers") or {}).get(name, {})
        encrypted = entry.get("encrypted_api_key")
        if name in {"deepseek", "groq"} and not encrypted:
            if name == "deepseek" and self.settings.deepseek_api_key:
                platform_spec = ProviderSpec(
                    name="deepseek",
                    base_url=self.settings.deepseek_base_url,
                    model=self.settings.deepseek_model,
                    api_key=self.settings.deepseek_api_key,
                )
                provider = self.factory(platform_spec)
                self.rate_limiter.reserve_builtin(user_id)
                return PreparedProvider(provider=provider, mode="builtin", provider_name="deepseek")
            raise ProviderConfigurationError(f"Add an API key for {name} in Provider settings.")
        api_key = self.cipher.decrypt(encrypted) if encrypted else None
        base_url, model = self._defaults(name)
        base_url = entry.get("base_url") or base_url
        model = entry.get("model") or model
        if name == "ollama" and not base_url:
            raise ProviderConfigurationError("Ollama requires a base URL in Provider settings.")
        provider = self.factory(ProviderSpec(name=name, base_url=base_url, model=model, api_key=api_key))
        return PreparedProvider(provider=provider, mode="own", provider_name=name)

    def _defaults(self, name: str) -> tuple[str, str]:
        if name == "deepseek":
            return self.settings.deepseek_base_url, self.settings.deepseek_model
        if name == "groq":
            return self.settings.groq_base_url, self.settings.groq_model
        return self.settings.ollama_base_url, self.settings.ollama_model
