from backend.app.config import Settings
from backend.app.extraction.providers.openai_compatible import OpenAICompatibleProvider


def create(settings: Settings) -> OpenAICompatibleProvider:
    if not settings.groq_api_key:
        raise ValueError("GROQ_API_KEY is required for Groq.")
    return OpenAICompatibleProvider("groq", settings.groq_base_url, settings.groq_api_key, settings.groq_model)