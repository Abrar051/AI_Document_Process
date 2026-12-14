from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobStatus(StrEnum):
    queued = "queued"
    processing = "processing"
    completed = "completed"
    needs_review = "needs_review"
    failed = "failed"


class FieldValue(BaseModel):
    value: Any | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    source: str | None = None


class LineItem(BaseModel):
    description: FieldValue = Field(default_factory=FieldValue)
    quantity: FieldValue = Field(default_factory=FieldValue)
    unit_price: FieldValue = Field(default_factory=FieldValue)
    amount: FieldValue = Field(default_factory=FieldValue)


class Invoice(BaseModel):
    invoice_number: FieldValue = Field(default_factory=FieldValue)
    invoice_date: FieldValue = Field(default_factory=FieldValue)
    supplier_name: FieldValue = Field(default_factory=FieldValue)
    customer_name: FieldValue = Field(default_factory=FieldValue)
    subtotal: FieldValue = Field(default_factory=FieldValue)
    tax: FieldValue = Field(default_factory=FieldValue)
    total: FieldValue = Field(default_factory=FieldValue)
    currency: FieldValue = Field(default_factory=FieldValue)
    line_items: list[LineItem] = Field(default_factory=list)


class ValidationIssue(BaseModel):
    code: str
    message: str
    field: str | None = None
    severity: str = "warning"


class DocumentRecord(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str | None = Field(default=None, alias="_id")
    filename: str
    content_type: str
    size_bytes: int
    status: JobStatus = JobStatus.queued
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    extracted_text: str = ""
    invoice: Invoice = Field(default_factory=Invoice)
    validation_issues: list[ValidationIssue] = Field(default_factory=list)
    needs_review: bool = False
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    embedding: list[float] = Field(default_factory=list, exclude=True)


class AuthCredentials(BaseModel):
    username: str
    password: str


class UploadAccepted(BaseModel):
    id: str
    filename: str
    status: JobStatus


class CorrectionRequest(BaseModel):
    fields: dict[str, Any]
    corrected_by: str = "user"


class SemanticSearchRequest(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=100)


class ProviderEntryUpdate(BaseModel):
    api_key: str | None = None
    base_url: str | None = None
    model: str | None = None


class ProviderSettingsUpdate(BaseModel):
    mode: str
    provider: str | None = None
    providers: dict[str, ProviderEntryUpdate] = Field(default_factory=dict)


class ExtractedContent(BaseModel):
    text: str
    pages: int = 0
    tables: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)