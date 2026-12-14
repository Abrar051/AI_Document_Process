import hashlib
from decimal import Decimal, InvalidOperation
from typing import Any

from backend.app.models.schemas import Invoice, ValidationIssue

REQUIRED_FIELDS = ("invoice_number", "invoice_date", "supplier_name", "total", "currency")


def validate_invoice(invoice: Invoice, duplicate_hashes: set[str] | None = None, tolerance: Decimal = Decimal("0.02")) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for field in REQUIRED_FIELDS:
        if getattr(invoice, field).value in (None, ""):
            issues.append(ValidationIssue(code="missing_field", field=field, message=f"Required field '{field}' is missing."))

    amount_fields = ("subtotal", "tax", "total")
    parsed: dict[str, Decimal | None] = {}
    for field in amount_fields:
        value = getattr(invoice, field).value
        try:
            parsed[field] = None if value is None else Decimal(str(value))
            if parsed[field] is not None and parsed[field] < 0:
                issues.append(ValidationIssue(code="negative_amount", field=field, message=f"'{field}' cannot be negative."))
        except (InvalidOperation, ValueError):
            parsed[field] = None
            if value is not None:
                issues.append(ValidationIssue(code="invalid_numeric", field=field, message=f"'{field}' must be numeric."))

    if parsed["subtotal"] is not None and parsed["tax"] is not None and parsed["total"] is not None:
        if abs(parsed["subtotal"] + parsed["tax"] - parsed["total"]) > tolerance:
            issues.append(ValidationIssue(code="total_mismatch", field="total", message="Subtotal plus tax does not equal total."))

    item_amounts: list[Decimal] = []
    invalid_item = False
    for index, item in enumerate(invoice.line_items):
        value = item.amount.value
        if value is None:
            continue
        try:
            item_amount = Decimal(str(value))
            if item_amount < 0:
                issues.append(ValidationIssue(code="negative_amount", field=f"line_items.{index}.amount", message="Line item amount cannot be negative."))
            item_amounts.append(item_amount)
        except (InvalidOperation, ValueError):
            invalid_item = True
            issues.append(ValidationIssue(code="invalid_numeric", field=f"line_items.{index}.amount", message="Line item amount must be numeric."))
    if invoice.line_items and item_amounts and not invalid_item and parsed["subtotal"] is not None:
        if abs(sum(item_amounts, Decimal(0)) - parsed["subtotal"]) > tolerance:
            issues.append(ValidationIssue(code="subtotal_mismatch", field="subtotal", message="Line item amounts do not equal subtotal."))

    if duplicate_hashes:
        duplicate_key = invoice_duplicate_key(invoice)
        if duplicate_key and duplicate_key in duplicate_hashes:
            issues.append(ValidationIssue(code="duplicate_invoice", field="invoice_number", message="An invoice with this supplier and invoice number already exists."))
    return issues


def invoice_duplicate_key(invoice: Invoice) -> str | None:
    supplier = _normalized(invoice.supplier_name.value)
    number = _normalized(invoice.invoice_number.value)
    if not supplier or not number:
        return None
    return hashlib.sha256(f"{supplier}|{number}".encode("utf-8")).hexdigest()


def _normalized(value: Any) -> str:
    return " ".join(str(value).strip().casefold().split()) if value is not None else ""