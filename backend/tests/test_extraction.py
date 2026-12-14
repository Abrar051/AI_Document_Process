from backend.app.extraction.extractor import extract_invoice
from backend.app.extraction.providers.mock import MockProvider


class FixedProvider:
    name = "fixed"

    def __init__(self, value):
        self.value = value

    def complete_json(self, prompt):
        return self.value


def test_mock_provider_leaves_unknown_invoice_values_null():
    invoice = extract_invoice("Invoice Number: not present", provider=MockProvider())
    assert invoice.invoice_number.value is None
    assert invoice.total.value is None
    assert invoice.line_items == []


def test_provider_extraction_preserves_confidence_and_value():
    invoice = extract_invoice(
        "Invoice No: X-1",
        provider=FixedProvider({"invoice": {"invoice_number": {"value": "X-1", "confidence": 0.96, "source": "Invoice No: X-1"}}}),
    )
    assert invoice.invoice_number.value == "X-1"
    assert invoice.invoice_number.confidence == 0.96
    assert invoice.invoice_number.source == "Invoice No: X-1"


def test_extraction_rejects_malformed_values():
    import pytest

    from backend.app.extraction.extractor import ExtractionError

    with pytest.raises(ExtractionError):
        extract_invoice("some text", provider=FixedProvider({"invoice": {"line_items": "not a list"}}))