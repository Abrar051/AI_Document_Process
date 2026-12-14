from backend.app.config import Settings
from backend.app.extraction.providers.openai_compatible import OpenAICompatibleProvider


def create(settings: Settings) -> OpenAICompatibleProvider:
    if not settings.deepseek_api_key:
        raise ValueError("DEEPSEEK_API_KEY is required for DeepSeek.")
    return OpenAICompatibleProvider("deepseek", settings.deepseek_base_url, settings.deepseek_api_key, settings.deepseek_model)