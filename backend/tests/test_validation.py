from decimal import Decimal

from backend.app.models.schemas import FieldValue, Invoice
from backend.app.validation.rules import invoice_duplicate_key, validate_invoice


def _value(value):
    return FieldValue(value=value)


def test_total_and_line_item_tolerance_boundaries():
    invoice = Invoice(
        invoice_number=_value("I-1"), invoice_date=_value("2026-01-01"), supplier_name=_value("Shop"),
        subtotal=_value("10.00"), tax=_value("1.00"), total=_value("11.02"), currency=_value("USD"),
        line_items=[{"amount": _value("10.02")}],
    )
    assert not {issue.code for issue in validate_invoice(invoice)} & {"total_mismatch", "subtotal_mismatch"}
    invoice.total.value = "11.03"
    invoice.line_items[0].amount.value = "10.03"
    assert {issue.code for issue in validate_invoice(invoice)} >= {"total_mismatch", "subtotal_mismatch"}


def test_missing_and_invalid_numeric_fields_are_reported():
    invoice = Invoice(total=_value("not-a-number"))
    codes = {issue.code for issue in validate_invoice(invoice)}
    assert "missing_field" in codes
    assert "invalid_numeric" in codes


def test_duplicate_is_detected_by_normalized_supplier_and_number():
    original = Invoice(invoice_number=_value("A-2"), supplier_name=_value(" Acme   LLC "))
    duplicate = Invoice(invoice_number=_value("a-2"), supplier_name=_value("acme llc"))
    key = invoice_duplicate_key(original)
    assert key
    assert "duplicate_invoice" in {issue.code for issue in validate_invoice(duplicate, {key})}