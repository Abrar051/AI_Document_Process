import os

from cryptography.fernet import Fernet

# Keep the test process hermetic: never use the real database or paid LLM from .env.
os.environ["MONGO_URI"] = ""
os.environ["LLM_PROVIDER"] = "mock"
os.environ["LLM_FALLBACKS"] = ""
os.environ["APP_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["BCRYPT_ROUNDS"] = "4"
os.environ["DEEPSEEK_API_KEY"] = "sk-test-builtin-1234"
os.environ["BUILTIN_DAILY_LIMIT"] = "1000"
os.environ["BUILTIN_PER_MINUTE_LIMIT"] = "1000"

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app


class FixedProvider:
    name = "fixed"

    def __init__(self, spec=None, calls: list | None = None) -> None:
        self.spec = spec
        self.calls = calls if calls is not None else []

    def complete_json(self, prompt: str) -> dict:
        self.calls.append(prompt)
        return {"invoice": {}}


class RecordingFactory:
    def __init__(self) -> None:
        self.specs = []
        self.calls = []

    def __call__(self, spec):
        self.specs.append(spec)
        return FixedProvider(spec, self.calls)


@pytest.fixture
def anon_client(tmp_path, monkeypatch):
    import backend.app.main as main

    settings = Settings(
        _env_file=None,
        upload_dir=str(tmp_path / "uploads"),
        worker_concurrency=1,
        llm_provider="mock",
    )
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    factory = RecordingFactory()
    with TestClient(create_app(provider_factory=factory)) as test_client:
        yield test_client


@pytest.fixture
def client(anon_client):
    response = anon_client.post(
        "/api/v1/auth/register",
        json={"username": "alice", "password": "correct-horse"},
    )
    assert response.status_code == 201, response.text
    return anon_client


def register(client: TestClient, username: str, password: str = "correct-horse"):
    response = client.post("/api/v1/auth/register", json={"username": username, "password": password})
    assert response.status_code == 201, response.text
    return response


def login(client: TestClient, username: str, password: str = "correct-horse"):
    response = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response


def logout(client: TestClient):
    response = client.post("/api/v1/auth/logout")
    assert response.status_code == 204, response.text
    return response


def wait_for_status(client: TestClient, document_id: str, final_statuses: set[str] | None = None) -> dict:
    import time

    final_statuses = final_statuses or {"completed", "needs_review", "failed"}
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/documents/{document_id}/status")
        record = response.json()
        if record["status"] in final_statuses:
            return record
        time.sleep(0.02)
    raise AssertionError(f"Document {document_id} did not finish in time")