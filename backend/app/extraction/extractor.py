from typing import Any

from pydantic import ValidationError

from backend.app.extraction.prompts import build_attachment_prompt, build_extraction_prompt
from backend.app.extraction.providers.base import DocumentAttachment, LLMProvider
from backend.app.extraction.providers.registry import get_provider
from backend.app.models.schemas import Invoice


class ExtractionError(RuntimeError):
    pass


def extract_invoice(
    text: str,
    provider: LLMProvider | None = None,
    attachment: DocumentAttachment | None = None,
) -> Invoice:
    provider = provider or get_provider()
    uses_attachment = attachment is not None and getattr(provider, "supports_attachments", False)
    if not uses_attachment and not text.strip():
        return Invoice()
    try:
        if uses_attachment and attachment is not None:
            result: dict[str, Any] = provider.complete_json_with_attachment(build_attachment_prompt(), attachment)
        else:
            result = provider.complete_json(build_extraction_prompt(text))
        payload = result.get("invoice", result)
        invoice = Invoice.model_validate(payload)
        _set_default_sources(invoice)
        return invoice
    except (ValidationError, TypeError, ValueError, RuntimeError) as exc:
        raise ExtractionError(f"Invoice extraction failed: {exc}") from exc


def _set_default_sources(invoice: Invoice) -> None:
    for field in Invoice.model_fields:
        value = getattr(invoice, field)
        if isinstance(value, list):
            for item in value:
                for item_field in type(item).model_fields:
                    _fill_source(getattr(item, item_field))
        else:
            _fill_source(value)


def _fill_source(field_value: Any) -> None:
    if field_value.value is not None and field_value.source is None:
        field_value.source = "document_text"
