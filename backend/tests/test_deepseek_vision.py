import json
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.app.config import Settings
from backend.app.extraction.extractor import extract_invoice
from backend.app.extraction.providers.base import DocumentAttachment
from backend.app.extraction.providers.deepseek import DeepSeekProvider
from backend.app.main import create_app
from backend.tests.conftest import register, wait_for_status


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def _chat_response(invoice: dict) -> FakeResponse:
    return FakeResponse({"choices": [{"message": {"content": json.dumps({"invoice": invoice})}}]})


def _image_bytes(fmt: str = "PNG") -> bytes:
    output = BytesIO()
    Image.new("RGB", (16, 16), "white").save(output, format=fmt)
    return output.getvalue()


def test_deepseek_sends_image_inline_as_vision_content(monkeypatch):
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return _chat_response({"invoice_number": {"value": "INV-IMG", "confidence": 0.9}})

    monkeypatch.setattr("backend.app.extraction.providers.openai_compatible.httpx.post", fake_post)
    provider = DeepSeekProvider("https://api.deepseek.com", "sk-test", "deepseek-flash")
    result = provider.complete_json_with_attachment(
        "Extract the invoice.",
        DocumentAttachment("invoice.png", "image/png", _image_bytes()),
    )

    assert result["invoice"]["invoice_number"]["value"] == "INV-IMG"
    assert len(calls) == 1
    url, kwargs = calls[0]
    assert url == "https://api.deepseek.com/chat/completions"
    assert kwargs["json"]["model"] == "deepseek-flash"
    content = kwargs["json"]["messages"][0]["content"]
    assert [part["type"] for part in content] == ["text", "image_url"]
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert content[1]["image_url"]["detail"] == "high"


def test_deepseek_converts_tiff_to_png_before_sending(monkeypatch):
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return _chat_response({"invoice_number": {"value": "INV-TIFF", "confidence": 0.8}})

    monkeypatch.setattr("backend.app.extraction.providers.openai_compatible.httpx.post", fake_post)
    provider = DeepSeekProvider("https://api.deepseek.com", "sk-test", "deepseek-flash")
    provider.complete_json_with_attachment(
        "Extract the invoice.",
        DocumentAttachment("scan.tiff", "image/tiff", _image_bytes("TIFF")),
    )

    content = calls[0][1]["json"]["messages"][0]["content"]
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_deepseek_uploads_pdf_and_references_file_id(monkeypatch):
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        if url.endswith("/files"):
            return FakeResponse({"id": "file-api-123"})
        return _chat_response({"invoice_number": {"value": "INV-PDF", "confidence": 0.8}})

    monkeypatch.setattr("backend.app.extraction.providers.openai_compatible.httpx.post", fake_post)
    provider = DeepSeekProvider("https://api.deepseek.com", "sk-test", "deepseek-flash")
    attachment = DocumentAttachment("invoice.pdf", "application/pdf", b"%PDF-1.4 fake")
    provider.complete_json_with_attachment("Extract the invoice.", attachment)

    assert len(calls) == 2
    upload_url, upload_kwargs = calls[0]
    assert upload_url == "https://api.deepseek.com/files"
    assert upload_kwargs["headers"]["Authorization"] == "Bearer sk-test"
    fields = upload_kwargs["files"]
    names = [field[0] for field in fields]
    assert names.index("purpose") < names.index("file")
    purpose_entry = fields[names.index("purpose")]
    assert purpose_entry[1][1] == "text_recognition"
    file_entry = fields[names.index("file")]
    assert file_entry[1][0] == "invoice.pdf"
    assert file_entry[1][1] == attachment.data

    chat_url, chat_kwargs = calls[1]
    assert chat_url == "https://api.deepseek.com/chat/completions"
    content = chat_kwargs["json"]["messages"][0]["content"]
    assert content[0] == {"type": "file", "file_id": "file-api-123"}
    assert content[1]["type"] == "text"


@pytest.mark.parametrize("filename", ["invoice.csv", "invoice.xlsx", "invoice.xls"])
def test_deepseek_uploads_spreadsheets_as_user_data(monkeypatch, filename):
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        if url.endswith("/files"):
            return FakeResponse({"id": "file-api-sheet"})
        return _chat_response({"invoice_number": {"value": "INV-XLS", "confidence": 0.7}})

    monkeypatch.setattr("backend.app.extraction.providers.openai_compatible.httpx.post", fake_post)
    provider = DeepSeekProvider("https://api.deepseek.com", "sk-test", "deepseek-flash")
    provider.complete_json_with_attachment(
        "Extract the invoice.",
        DocumentAttachment(filename, "application/octet-stream", b"a,b\n1,2\n"),
    )

    fields = calls[0][1]["files"]
    purpose = next(field for field in fields if field[0] == "purpose")
    assert purpose[1][1] == "user_data"


def test_extract_invoice_uses_attachment_prompt_for_attachment_providers():
    class AttachedProvider:
        name = "deepseek"
        supports_attachments = True

        def complete_json(self, prompt):
            raise AssertionError("Text-only path should not be used")

        def complete_json_with_attachment(self, prompt, attachment):
            assert "attached document" in prompt
            assert attachment.filename == "invoice.png"
            return {"invoice": {"invoice_number": {"value": "INV-A", "confidence": 0.9}}}

    invoice = extract_invoice(
        "",
        provider=AttachedProvider(),
        attachment=DocumentAttachment("invoice.png", "image/png", b"image"),
    )
    assert invoice.invoice_number.value == "INV-A"


def test_image_upload_skips_local_ocr_and_sends_attachment(tmp_path, monkeypatch):
    import backend.app.main as main

    class AttachmentProvider:
        name = "deepseek"
        supports_attachments = True

        def __init__(self):
            self.attachments = []

        def complete_json(self, prompt):
            raise AssertionError("Expected attachment extraction")

        def complete_json_with_attachment(self, prompt, attachment):
            self.attachments.append(attachment)
            return {
                "invoice": {
                    "invoice_number": {"value": "INV-IMG", "confidence": 0.95, "source": "invoice.png"},
                    "invoice_date": {"value": "2026-12-15", "confidence": 0.9},
                    "supplier_name": {"value": "Acme", "confidence": 0.9},
                    "total": {"value": 10.0, "confidence": 0.9},
                    "currency": {"value": "USD", "confidence": 0.9},
                }
            }

    provider = AttachmentProvider()
    settings = Settings(
        _env_file=None,
        upload_dir=str(tmp_path / "uploads"),
        worker_concurrency=1,
        llm_provider="mock",
    )
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    with TestClient(create_app(provider_factory=lambda spec: provider)) as client:
        register(client, "alice")
        png = _image_bytes()
        response = client.post(
            "/api/v1/documents",
            files={"files": ("invoice.png", png, "image/png")},
        )
        assert response.status_code == 202, response.text
        document_id = response.json()[0]["id"]
        status = wait_for_status(client, document_id)
        assert status["status"] in {"completed", "needs_review"}
        record = client.get(f"/api/v1/documents/{document_id}").json()

    assert record["invoice"]["invoice_number"]["value"] == "INV-IMG"
    assert len(provider.attachments) == 1
    assert provider.attachments[0].filename == "invoice.png"
    assert provider.attachments[0].data == png


def test_pdf_skip_ocr_leaves_scanned_pages_for_provider(tmp_path, monkeypatch):
    import pymupdf as fitz

    from backend.app.processing import pdf

    path = tmp_path / "scan.pdf"
    document = fitz.open()
    document.new_page()
    document.save(path)
    document.close()

    def fail_ocr(_):
        raise AssertionError("Local OCR should not be called")

    monkeypatch.setattr(pdf, "ocr_image", fail_ocr)
    text, pages, stats = pdf.extract_pdf(path, skip_ocr=True)

    assert pages == 1
    assert text == ""
    assert stats == {"digital_pages": 0, "ocr_pages": 1}
