import asyncio
from pathlib import Path
from typing import Any

from backend.app.config import Settings
from backend.app.db.repository import DocumentRepository
from backend.app.extraction.extractor import extract_invoice
from backend.app.extraction.providers.base import DocumentAttachment
from backend.app.extraction.providers.mock import MockProvider
from backend.app.models.schemas import JobStatus
from backend.app.processing.pipeline import process_document
from backend.app.search.embeddings import embed_text
from backend.app.services.provider_service import UserProviderService
from backend.app.services.rate_limiter import RateLimitExceeded
from backend.app.validation.rules import invoice_duplicate_key, validate_invoice


class DocumentQueue:
    def __init__(self, repository: DocumentRepository, settings: Settings, provider_service: UserProviderService) -> None:
        self.repository = repository
        self.settings = settings
        self.provider_service = provider_service
        self.queue: asyncio.Queue[tuple[str, str, str] | None] = asyncio.Queue()
        self.workers: list[asyncio.Task] = []

    async def start(self) -> None:
        self.workers = [asyncio.create_task(self._worker()) for _ in range(max(1, self.settings.worker_concurrency))]

    async def stop(self) -> None:
        for _ in self.workers:
            await self.queue.put(None)
        if self.workers:
            await asyncio.gather(*self.workers, return_exceptions=True)
        self.workers.clear()

    async def enqueue(self, document_id: str, path: str, filename: str) -> None:
        await self.queue.put((document_id, path, filename))

    async def _worker(self) -> None:
        while True:
            item = await self.queue.get()
            try:
                if item is None:
                    return
                await asyncio.to_thread(self._process, *item)
            finally:
                self.queue.task_done()

    def _process(self, document_id: str, path: str, filename: str) -> None:
        owner_id: str | None = None
        try:
            existing = self.repository.get_any(document_id)
            if existing is None:
                return
            owner_id = existing.get("user_id")
            if not owner_id:
                self.repository.update_any(
                    document_id,
                    {"status": JobStatus.failed.value, "error": "Document owner is missing; processing is not allowed."},
                )
                return

            self.repository.update_any(document_id, {"status": JobStatus.processing.value, "error": None})
            provider_name = self.provider_service.selected_provider_name(owner_id)
            use_attachment = provider_name == "deepseek"
            content = process_document(
                path,
                filename,
                max_pdf_pages=self.settings.max_pdf_pages,
                skip_ocr=use_attachment,
            )
            attachment = None
            if use_attachment and Path(path).is_file():
                attachment = DocumentAttachment(
                    filename=filename,
                    content_type=existing.get("content_type") or "application/octet-stream",
                    data=Path(path).read_bytes(),
                )
            if content.text.strip() or attachment is not None:
                prepared = self.provider_service.prepare(owner_id)
                invoice = extract_invoice(content.text, provider=prepared.provider, attachment=attachment)
            else:
                invoice = extract_invoice(content.text, provider=MockProvider())
            duplicate_hash = invoice_duplicate_key(invoice)
            duplicate_hashes = self.repository.duplicate_hashes(owner_id)
            issues = validate_invoice(invoice, duplicate_hashes=duplicate_hashes)
            needs_review = bool(issues)
            status = JobStatus.needs_review.value if needs_review else JobStatus.completed.value
            fields: dict[str, Any] = {
                "status": status,
                "extracted_text": content.text,
                "invoice": invoice.model_dump(mode="json"),
                "validation_issues": [issue.model_dump(mode="json") for issue in issues],
                "needs_review": needs_review,
                "metadata": (existing.get("metadata", {}) | content.metadata | {"pages": content.pages, "tables": content.tables}),
                "embedding": embed_text(content.text),
            }
            if duplicate_hash:
                fields["duplicate_hash"] = duplicate_hash
            self.repository.update_any(document_id, fields)
            self.repository.add_history(document_id, owner_id, "processed", {"status": status, "issue_count": len(issues)})
        except RateLimitExceeded as exc:
            try:
                self.repository.update_any(document_id, {"status": JobStatus.failed.value, "error": str(exc)})
                if owner_id:
                    self.repository.add_history(document_id, owner_id, "failed", {"error": str(exc), "reason": "rate_limited"})
            except Exception:
                pass
        except Exception as exc:
            try:
                self.repository.update_any(document_id, {"status": JobStatus.failed.value, "error": str(exc)})
                if owner_id:
                    self.repository.add_history(document_id, owner_id, "failed", {"error": str(exc)})
            except Exception:
                pass