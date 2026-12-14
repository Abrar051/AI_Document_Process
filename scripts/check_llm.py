"""Verify the platform built-in DeepSeek credentials.

Per-user keys are saved and checked inside the web app; this script only
validates the platform key used for the built-in provider.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.config import get_settings
from backend.app.extraction.providers.openai_compatible import OpenAICompatibleProvider


def main() -> int:
    settings = get_settings()
    key_state = "set" if settings.deepseek_api_key else "missing"
    print(f"built-in provider: deepseek | model={settings.deepseek_model} | key={key_state}")
    print(f"built-in limits: {settings.builtin_daily_limit}/day, {settings.builtin_per_minute_limit}/minute")
    if not settings.deepseek_api_key:
        print("DEEPSEEK_API_KEY is missing; set the platform built-in key.")
        return 1
    provider = OpenAICompatibleProvider(
        "deepseek",
        settings.deepseek_base_url,
        settings.deepseek_api_key,
        settings.deepseek_model,
    )
    try:
        response = provider.complete_json('Reply with JSON {"ok": true} and nothing else.')
    except Exception as exc:
        print(f"call failed: {exc}")
        return 1
    print(f"response: {response}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
