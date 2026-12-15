from contextlib import contextmanager

from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.tests.conftest import RecordingFactory, register, wait_for_status

CSV_BODY = b"invoice_number,total\nINV-1,10.00\n"


@contextmanager
def custom_client(tmp_path, monkeypatch, factory, **overrides):
    import backend.app.main as main

    settings = Settings(
        _env_file=None,
        upload_dir=str(tmp_path / "uploads"),
        worker_concurrency=1,
        llm_provider="mock",
        **overrides,
    )
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    with TestClient(create_app(provider_factory=factory)) as client:
        yield client


def upload_and_wait(client, filename="invoice.csv"):
    response = client.post("/api/v1/documents", files={"files": (filename, CSV_BODY, "text/csv")})
    assert response.status_code == 202, response.text
    document_id = response.json()[0]["id"]
    return document_id, wait_for_status(client, document_id)


def test_builtin_daily_limit_fails_documents_without_calling_provider(tmp_path, monkeypatch):
    factory = RecordingFactory()
    with custom_client(
        tmp_path,
        monkeypatch,
        factory,
        builtin_daily_limit=1,
        builtin_per_minute_limit=100,
    ) as client:
        register(client, "alice")

        _, first_status = upload_and_wait(client, "first.csv")
        assert first_status["status"] == "needs_review"
        assert len(factory.calls) == 1
        assert factory.specs[0].name == "deepseek"
        assert factory.specs[0].api_key == "sk-test-builtin-1234"
        assert "sk-test-builtin-1234" not in repr(factory.specs[0])

        _, second_status = upload_and_wait(client, "second.csv")
        assert second_status["status"] == "failed"
        assert "daily limit of 1" in second_status["error"]
        assert len(factory.calls) == 1


def test_own_key_bypasses_builtin_quota(tmp_path, monkeypatch):
    factory = RecordingFactory()
    with custom_client(
        tmp_path,
        monkeypatch,
        factory,
        builtin_daily_limit=1,
        builtin_per_minute_limit=100,
    ) as client:
        register(client, "alice")

        _, first_status = upload_and_wait(client, "first.csv")
        assert first_status["status"] == "needs_review"

        limited_id, limited_status = upload_and_wait(client, "second.csv")
        assert limited_status["status"] == "failed"

        user_id = client.get("/api/v1/auth/me").json()["id"]
        saved = client.put(
            "/api/v1/settings/providers",
            json={
                "mode": "own",
                "provider": "deepseek",
                "providers": {
                    "deepseek": {
                        "api_key": "sk-user-own-key",
                        "model": "deepseek-chat",
                        "base_url": "https://api.deepseek.com",
                    }
                },
            },
        )
        assert saved.status_code == 200, saved.text

        reprocessed = client.post(f"/api/v1/documents/{limited_id}/reprocess")
        assert reprocessed.status_code == 202
        final = wait_for_status(client, limited_id)

        assert final["status"] == "needs_review"
        assert len(factory.calls) == 2
        assert factory.specs[-1].api_key == "sk-user-own-key"
        assert client.app.state.rate_limiter.usage(user_id)["daily_used"] == 1


def test_own_mode_without_key_uses_platform_key_and_quota(tmp_path, monkeypatch):
    factory = RecordingFactory()
    with custom_client(
        tmp_path,
        monkeypatch,
        factory,
        builtin_daily_limit=10,
        builtin_per_minute_limit=100,
    ) as client:
        register(client, "alice")
        saved = client.put(
            "/api/v1/settings/providers",
            json={
                "mode": "own",
                "provider": "deepseek",
                "providers": {
                    "deepseek": {
                        "base_url": "https://user-controlled.example",
                        "model": "user-model",
                    }
                },
            },
        )
        assert saved.status_code == 200, saved.text

        _, status = upload_and_wait(client, "fallback.csv")
        assert status["status"] == "needs_review"
        assert len(factory.calls) == 1
        spec = factory.specs[-1]
        assert spec.api_key == "sk-test-builtin-1234"
        assert spec.base_url == "https://api.deepseek.com"
        assert spec.model == "deepseek-flash"
        user_id = client.get("/api/v1/auth/me").json()["id"]
        assert client.app.state.rate_limiter.usage(user_id)["daily_used"] == 1


def test_missing_builtin_key_fails_without_calling_provider(tmp_path, monkeypatch):
    factory = RecordingFactory()
    with custom_client(
        tmp_path,
        monkeypatch,
        factory,
        deepseek_api_key=None,
    ) as client:
        register(client, "alice")

        _, status = upload_and_wait(client)

        assert status["status"] == "failed"
        assert "Built-in DeepSeek is not configured" in status["error"]
        assert factory.specs == []
        assert factory.calls == []
