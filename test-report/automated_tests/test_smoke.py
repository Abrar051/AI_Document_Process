"""Small self-contained automated smoke tests for the document intelligence backend.

These tests never call paid APIs or the real database. They use mongomock, a
temporary test encryption key, and fake LLM providers.
"""

import os
import time
from io import BytesIO

from cryptography.fernet import Fernet

os.environ["MONGO_URI"] = ""
os.environ["LLM_PROVIDER"] = "mock"
os.environ["LLM_FALLBACKS"] = ""
os.environ.setdefault("APP_ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("BCRYPT_ROUNDS", "4")
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-test-builtin-1234")
os.environ.setdefault("BUILTIN_DAILY_LIMIT", "1000")
os.environ.setdefault("BUILTIN_PER_MINUTE_LIMIT", "1000")

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.models.schemas import Invoice
from backend.app.validation.rules import validate_invoice

FINAL_STATUSES = {"completed", "needs_review", "failed"}

INVOICE_PAYLOAD = {
    "invoice_number": {"value": "INV-SMOKE-1", "confidence": 0.95, "source": "invoice"},
    "invoice_date": {"value": "2026-12-15", "confidence": 0.9, "source": "invoice"},
    "supplier_name": {"value": "Acme Supplies", "confidence": 0.9, "source": "invoice"},
    "subtotal": {"value": 100.0, "confidence": 0.9, "source": "invoice"},
    "tax": {"value": 10.0, "confidence": 0.9, "source": "invoice"},
    "total": {"value": 110.0, "confidence": 0.9, "source": "invoice"},
    "currency": {"value": "USD", "confidence": 0.9, "source": "invoice"},
}


class TextProvider:
    name = "deepseek"
    supports_attachments = False

    def complete_json(self, prompt):
        return {"invoice": INVOICE_PAYLOAD}


class AttachmentProvider:
    name = "deepseek"
    supports_attachments = True

    def __init__(self):
        self.attachments = []

    def complete_json(self, prompt):
        raise AssertionError("Expected attachment extraction")

    def complete_json_with_attachment(self, prompt, attachment):
        self.attachments.append(attachment)
        return {"invoice": INVOICE_PAYLOAD}


def _png_bytes() -> bytes:
    output = BytesIO()
    Image.new("RGB", (32, 32), "white").save(output, format="PNG")
    return output.getvalue()


def _wait_for_document(client: TestClient, document_id: str, timeout: float = 8.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        record = client.get(f"/api/v1/documents/{document_id}").json()
        if record["status"] in FINAL_STATUSES:
            return record
        time.sleep(0.02)
    raise AssertionError(f"Document {document_id} did not finish in time")


@pytest.fixture
def make_client(tmp_path, monkeypatch):
    import backend.app.main as main

    def _make(provider=None):
        settings = Settings(
            _env_file=None,
            upload_dir=str(tmp_path / "uploads"),
            worker_concurrency=1,
            llm_provider="mock",
        )
        monkeypatch.setattr(main, "get_settings", lambda: settings)
        factory = (lambda spec: provider) if provider is not None else None
        return TestClient(create_app(provider_factory=factory))

    return _make


def register(client: TestClient, username: str = "smoke_user") -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "correct-horse"},
    )
    assert response.status_code == 201, response.text


def test_health_endpoint_is_public(make_client):
    with make_client() as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_register_login_logout_flow(make_client):
    with make_client() as client:
        register(client)
        assert client.get("/api/v1/auth/me").status_code == 200
        assert client.post("/api/v1/auth/logout").status_code == 204
        assert client.get("/api/v1/auth/me").status_code == 401
        login = client.post(
            "/api/v1/auth/login",
            json={"username": "smoke_user", "password": "correct-horse"},
        )
        assert login.status_code == 200, login.text
        assert client.get("/api/v1/auth/me").status_code == 200


def test_validation_detects_missing_fields_and_total_mismatch():
    missing = Invoice.model_validate({"invoice_number": {"value": "A-1"}})
    codes = {issue.code for issue in validate_invoice(missing)}
    assert "missing_field" in codes

    mismatched = Invoice.model_validate(
        {
            "invoice_number": {"value": "A-1"},
            "invoice_date": {"value": "2026-12-15"},
            "supplier_name": {"value": "Acme"},
            "subtotal": {"value": 100},
            "tax": {"value": 5},
            "total": {"value": 110},
            "currency": {"value": "USD"},
        }
    )
    assert "total_mismatch" in {issue.code for issue in validate_invoice(mismatched)}


def test_csv_upload_extracts_invoice(make_client):
    csv_body = (
        b"invoice_number,invoice_date,supplier_name,subtotal,tax,total,currency\n"
        b"INV-SMOKE-1,2026-12-15,Acme Supplies,100,10,110,USD\n"
    )
    with make_client(TextProvider()) as client:
        register(client)
        response = client.post(
            "/api/v1/documents",
            files={"files": ("invoice.csv", csv_body, "text/csv")},
        )
        assert response.status_code == 202, response.text
        document_id = response.json()[0]["id"]
        record = _wait_for_document(client, document_id)
    assert record["status"] == "completed"
    assert record["invoice"]["invoice_number"]["value"] == "INV-SMOKE-1"


def test_png_upload_uses_attachment_without_local_ocr(make_client):
    provider = AttachmentProvider()
    png = _png_bytes()
    with make_client(provider) as client:
        register(client)
        response = client.post(
            "/api/v1/documents",
            files={"files": ("invoice.png", png, "image/png")},
        )
        assert response.status_code == 202, response.text
        document_id = response.json()[0]["id"]
        record = _wait_for_document(client, document_id)
    assert record["status"] == "completed"
    assert record["invoice"]["invoice_number"]["value"] == "INV-SMOKE-1"
    assert len(provider.attachments) == 1
    assert provider.attachments[0].filename == "invoice.png"
    assert provider.attachments[0].data == png


def test_upload_rejects_bad_type_and_oversized_file(make_client):
    with make_client() as client:
        register(client)
        bad_type = client.post(
            "/api/v1/documents",
            files={"files": ("malware.exe", b"data", "application/octet-stream")},
        )
        assert bad_type.status_code == 415

        client.app.state.settings.max_upload_bytes = 4
        too_large = client.post(
            "/api/v1/documents",
            files={"files": ("large.csv", b"12345", "text/csv")},
        )
        assert too_large.status_code == 413


def test_provider_settings_default_to_builtin_deepseek(make_client):
    with make_client() as client:
        register(client)
        response = client.get("/api/v1/settings/providers")
        assert response.status_code == 200
        body = response.json()
    assert body["mode"] == "builtin"
    assert body["builtin"]["available"] is True
    assert body["builtin"]["provider"] == "deepseek"
    assert body["builtin"]["model"] == "deepseek-flash"
