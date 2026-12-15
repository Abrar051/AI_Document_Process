from pathlib import Path
from typing import Callable

import pymupdf as fitz

from backend.app.processing.ocr import ocr_image


class PdfProcessingError(Exception):
    pass


def extract_pdf(
    path: str | Path,
    max_pages: int = 1000,
    progress: Callable[[int, int], None] | None = None,
    skip_ocr: bool = False,
) -> tuple[str, int, dict[str, int]]:
    """Extract text page-by-page, OCRing pages with no text layer unless skip_ocr is set."""
    chunks: list[str] = []
    digital_pages = 0
    ocr_pages = 0
    try:
        with fitz.open(path) as document:
            if document.page_count > max_pages:
                raise PdfProcessingError(f"PDF has {document.page_count} pages; limit is {max_pages}.")
            total = document.page_count
            for index in range(total):
                page = document.load_page(index)
                text = page.get_text("text").strip()
                if text:
                    digital_pages += 1
                else:
                    ocr_pages += 1
                    if not skip_ocr:
                        pixmap = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
                        text = ocr_image(pixmap.tobytes("png"))
                if text:
                    chunks.append(f"[Page {index + 1}]\n{text}")
                if progress:
                    progress(index + 1, total)
    except PdfProcessingError:
        raise
    except Exception as exc:
        raise PdfProcessingError(f"Unable to read PDF: {exc}") from exc
    return "\n\n".join(chunks), total, {"digital_pages": digital_pages, "ocr_pages": ocr_pages}