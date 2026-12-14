import re
from datetime import datetime, timezone
from typing import Any

from backend.app.config import Settings
from backend.app.db.provider_settings_repository import ProviderSettingsRepository
from backend.app.security.crypto import SecretCipher
from backend.app.services.rate_limiter import RateLimiter

PROVIDER_NAMES = ("deepseek", "groq", "ollama")
_BASE_URL_PATTERN = re.compile(r"^https?://\S+$")


class ProviderSettingsError(ValueError):
    pass


class ProviderSettingsService:
    def __init__(
        self,
        settings: Settings,
        repository: ProviderSettingsRepository,
        cipher: SecretCipher,
        rate_limiter: RateLimiter,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.cipher = cipher
        self.rate_limiter = rate_limiter

    def overview(self, user_id: str) -> dict[str, Any]:
        document = self.repository.get(user_id) or {}
        mode = document.get("mode") or "builtin"
        provider = document.get("provider") if mode == "own" else None
        saved_providers = document.get("providers") or {}
        providers = {
            name: self._public_entry(name, saved_providers.get(name, {}))
            for name in PROVIDER_NAMES
        }
        return {
            "mode": mode,
            "provider": provider,
            "builtin": {
                "available": bool(self.settings.deepseek_api_key),
                "provider": "deepseek",
                "model": self.settings.deepseek_model,
                "daily_limit": self.settings.builtin_daily_limit,
                "per_minute_limit": self.settings.builtin_per_minute_limit,
                "usage": self.rate_limiter.usage(user_id),
            },
            "providers": providers,
        }

    def update(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        current = self.repository.get(user_id) or {}
        mode = payload.get("mode")
        if mode not in {"builtin", "own"}:
            raise ProviderSettingsError("mode must be 'builtin' or 'own'.")

        incoming = payload.get("providers") or {}
        if not isinstance(incoming, dict):
            raise ProviderSettingsError("providers must be an object.")
        merged = self._merge_providers(current.get("providers") or {}, incoming)

        provider: str | None = None
        if mode == "own":
            provider = payload.get("provider") or current.get("provider")
            if provider not in PROVIDER_NAMES:
                raise ProviderSettingsError("Choose a provider: deepseek, groq, or ollama.")
            entry = merged.get(provider, {})
            if provider in {"deepseek", "groq"} and not entry.get("encrypted_api_key"):
                platform_fallback = provider == "deepseek" and bool(self.settings.deepseek_api_key)
                if not platform_fallback:
                    raise ProviderSettingsError(f"Add an API key for {provider} before selecting it.")
            if provider == "ollama" and not (entry.get("base_url") or self.settings.ollama_base_url):
                raise ProviderSettingsError("Ollama requires a base URL.")

        self.repository.upsert(
            user_id,
            {
                "mode": mode,
                "provider": provider,
                "providers": merged,
            },
        )
        return self.overview(user_id)

    def _merge_providers(self, existing: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
        merged = {name: dict(value) for name, value in existing.items()}
        now = datetime.now(timezone.utc)
        for name, values in incoming.items():
            if name not in PROVIDER_NAMES:
                raise ProviderSettingsError(f"Unknown provider: {name}")
            if not isinstance(values, dict):
                raise ProviderSettingsError(f"Invalid settings for provider: {name}")
            entry = dict(merged.get(name, {}))

            if "api_key" in values:
                api_key = values["api_key"]
                if api_key is None:
                    pass
                elif not isinstance(api_key, str):
                    raise ProviderSettingsError("api_key must be a string.")
                elif api_key.strip():
                    cleaned = api_key.strip()
                    entry["encrypted_api_key"] = self.cipher.encrypt(cleaned)
                    entry["api_key_hint"] = self.cipher.mask(cleaned)
                else:
                    entry.pop("encrypted_api_key", None)
                    entry.pop("api_key_hint", None)

            if "base_url" in values:
                base_url = values["base_url"]
                if base_url is None or (isinstance(base_url, str) and not base_url.strip()):
                    entry.pop("base_url", None)
                elif not isinstance(base_url, str) or not _BASE_URL_PATTERN.match(base_url.strip()):
                    raise ProviderSettingsError("base_url must start with http:// or https://.")
                else:
                    entry["base_url"] = base_url.strip().rstrip("/")

            if "model" in values:
                model = values["model"]
                if model is None or (isinstance(model, str) and not model.strip()):
                    entry.pop("model", None)
                elif not isinstance(model, str):
                    raise ProviderSettingsError("model must be a string.")
                else:
                    entry["model"] = model.strip()

            entry["updated_at"] = now
            merged[name] = entry
        return merged

    def _public_entry(self, name: str, saved: dict[str, Any]) -> dict[str, Any]:
        base_url, model = self._defaults(name)
        encrypted = saved.get("encrypted_api_key")
        return {
            "api_key_configured": bool(encrypted),
            "api_key_hint": saved.get("api_key_hint") if encrypted else None,
            "base_url": saved.get("base_url") or base_url,
            "model": saved.get("model") or model,
        }

    def _defaults(self, name: str) -> tuple[str, str]:
        if name == "deepseek":
            return self.settings.deepseek_base_url, self.settings.deepseek_model
        if name == "groq":
            return self.settings.groq_base_url, self.settings.groq_model
        return self.settings.ollama_base_url, self.settings.ollama_model
