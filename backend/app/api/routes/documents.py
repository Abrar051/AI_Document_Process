import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile

from backend.app.auth.dependencies import CurrentUser
from backend.app.models.schemas import CorrectionRequest, JobStatus, UploadAccepted
from backend.app.validation.rules import invoice_duplicate_key, validate_invoice

router = APIRouter(prefix="/documents", tags=["documents"])


ALLOWED_UPLOAD_SUFFIXES = {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".xlsx", ".xls", ".csv"}


@router.post("", response_model=list[UploadAccepted], status_code=202)
async def upload_documents(request: Request, user: CurrentUser, files: list[UploadFile] = File(...)) -> list[UploadAccepted]:
    repository = request.app.state.repository
    settings = request.app.state.settings
    accepted: list[UploadAccepted] = []
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)

    validated: list[tuple[UploadFile, str, str]] = []
    for upload in files:
        filename = Path(upload.filename or "upload").name
        suffix = Path(filename).suffix.lower()
        if suffix not in ALLOWED_UPLOAD_SUFFIXES:
            raise HTTPException(status_code=415, detail=f"Unsupported file type: {suffix or 'unknown'}")
        declared_size = getattr(upload, "size", None)
        if declared_size is not None and declared_size > settings.max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"{filename} is {_format_bytes(declared_size)}; "
                    f"the per-file limit is {_format_bytes(settings.max_upload_bytes)}."
                ),
            )
        validated.append((upload, filename, suffix))

    declared_total = sum(getattr(upload, "size", 0) or 0 for upload, _, _ in validated)
    if declared_total > settings.max_total_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Selected files total {_format_bytes(declared_total)}; "
                f"the upload limit is {_format_bytes(settings.max_total_upload_bytes)}."
            ),
        )

    total_size = 0
    for upload, filename, suffix in validated:
        document_id = uuid.uuid4().hex
        destination = upload_dir / f"{document_id}{suffix}"
        size = 0
        try:
            with destination.open("wb") as output:
                while chunk := await upload.read(1024 * 1024):
                    size += len(chunk)
                    total_size += len(chunk)
                    if size > settings.max_upload_bytes:
                        raise HTTPException(
                            status_code=413,
                            detail=(
                                f"{filename} exceeds the per-file limit of "
                                f"{_format_bytes(settings.max_upload_bytes)}."
                            ),
                        )
                    if total_size > settings.max_total_upload_bytes:
                        raise HTTPException(
                            status_code=413,
                            detail=(
                                f"The upload exceeds the total limit of "
                                f"{_format_bytes(settings.max_total_upload_bytes)}."
                            ),
                        )
                    output.write(chunk)
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        finally:
            await upload.close()

        record: dict[str, Any] = {
            "filename": filename,
            "content_type": upload.content_type or "application/octet-stream",
            "size_bytes": size,
            "status": JobStatus.queued.value,
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
            "extracted_text": "",
            "invoice": {},
            "validation_issues": [],
            "needs_review": False,
            "metadata": {"source_path": str(destination.resolve())},
        }
        inserted_id = repository.create(user.id, record)
        repository.add_history(inserted_id, user.id, "uploaded", {"filename": filename, "size_bytes": size})
        await request.app.state.queue.enqueue(inserted_id, str(destination.resolve()), filename)
        accepted.append(UploadAccepted(id=inserted_id, filename=filename, status=JobStatus.queued))
    return accepted


def _format_bytes(value: int) -> str:
    megabyte = 1024 * 1024
    if value >= megabyte:
        amount = value / megabyte
        return f"{amount:.0f} MB" if amount.is_integer() else f"{amount:.1f} MB"
    if value >= 1024:
        return f"{value / 1024:.0f} KB"
    return f"{value} B"


@router.get("")
def list_documents(
    request: Request,
    user: CurrentUser,
    keyword: str | None = None,
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    if status and status not in {item.value for item in JobStatus}:
        raise HTTPException(status_code=422, detail="Invalid document status.")
    return [_public_record(record) for record in request.app.state.repository.search_documents(user.id, keyword, status, limit)]


@router.get("/{document_id}/status")
def document_status(request: Request, document_id: str, user: CurrentUser) -> dict[str, Any]:
    record = _get_document(request, document_id, user.id)
    return {"id": record["_id"], "status": record["status"], "error": record.get("error")}


@router.get("/{document_id}/history")
def document_history(request: Request, document_id: str, user: CurrentUser) -> list[dict[str, Any]]:
    _get_document(request, document_id, user.id)
    return request.app.state.repository.get_history(document_id, user.id)


@router.get("/{document_id}")
def get_document(request: Request, document_id: str, user: CurrentUser) -> dict[str, Any]:
    return _public_record(_get_document(request, document_id, user.id))


@router.patch("/{document_id}/fields")
def correct_fields(request: Request, document_id: str, correction: CorrectionRequest, user: CurrentUser) -> dict[str, Any]:
    record = _get_document(request, document_id, user.id)
    invoice = record.get("invoice") or {}
    unknown = set(correction.fields) - set(invoice)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown invoice fields: {', '.join(sorted(unknown))}")

    changed: dict[str, Any] = {}
    for field, value in correction.fields.items():
        if field == "line_items":
            invoice[field] = value
        else:
            current = invoice.get(field, {})
            if not isinstance(current, dict):
                current = {}
            current.update({"value": value, "confidence": 1.0, "source": f"manual:{correction.corrected_by}"})
            invoice[field] = current
        changed[field] = value

    from backend.app.models.schemas import Invoice

    parsed_invoice = Invoice.model_validate(invoice)
    duplicate_hash = invoice_duplicate_key(parsed_invoice)
    issues = validate_invoice(parsed_invoice, request.app.state.repository.duplicate_hashes(user.id) - {record.get("duplicate_hash")})
    update: dict[str, Any] = {
        "invoice": parsed_invoice.model_dump(mode="json"),
        "validation_issues": [issue.model_dump(mode="json") for issue in issues],
        "needs_review": bool(issues),
        "status": JobStatus.needs_review.value if issues else JobStatus.completed.value,
    }
    if duplicate_hash:
        update["duplicate_hash"] = duplicate_hash
    else:
        update["duplicate_hash"] = None
    request.app.state.repository.update(document_id, user.id, update)
    request.app.state.repository.add_history(document_id, user.id, "corrected", {"fields": changed, "corrected_by": correction.corrected_by})
    return _public_record(_get_document(request, document_id, user.id))


@router.post("/{document_id}/reprocess", status_code=202)
async def reprocess_document(request: Request, document_id: str, user: CurrentUser) -> dict[str, str]:
    record = _get_document(request, document_id, user.id)
    source_path = record.get("metadata", {}).get("source_path")
    if not source_path or not Path(source_path).is_file():
        raise HTTPException(status_code=409, detail="Original upload is unavailable for reprocessing.")
    request.app.state.repository.update(document_id, user.id, {
        "status": JobStatus.queued.value,
        "error": None,
        "validation_issues": [],
        "needs_review": False,
    })
    request.app.state.repository.add_history(document_id, user.id, "reprocess_requested", {})
    await request.app.state.queue.enqueue(document_id, source_path, record["filename"])
    return {"id": document_id, "status": JobStatus.queued.value}


def _get_document(request: Request, document_id: str, user_id: str) -> dict[str, Any]:
    record = request.app.state.repository.get(document_id, user_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return record


def _public_record(record: dict[str, Any]) -> dict[str, Any]:
    record = dict(record)
    record["id"] = str(record.pop("_id", record.get("id", "")))
    record.pop("embedding", None)
    record.pop("duplicate_hash", None)
    record.pop("user_id", None)
    return json.loads(json.dumps(record, default=_json_default))


def _json_default(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Not JSON serializable: {type(value).__name__}")