import mimetypes
from io import BytesIO
from pathlib import Path

from backend.app.models.schemas import ExtractedContent
from backend.app.processing.pdf import extract_pdf
from backend.app.processing.spreadsheet import extract_spreadsheet

SUPPORTED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".xlsx", ".xls", ".csv"}


class UnsupportedDocumentError(ValueError):
    pass


def process_document(
    path: str | Path,
    filename: str,
    max_pdf_pages: int = 1000,
    skip_ocr: bool = False,
) -> ExtractedContent:
    source = Path(path)
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise UnsupportedDocumentError(f"Unsupported file type: {extension or 'unknown'}")
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    if extension == ".pdf":
        text, pages, page_types = extract_pdf(source, max_pages=max_pdf_pages, skip_ocr=skip_ocr)
        return ExtractedContent(text=text, pages=pages, metadata={"page_types": page_types, "content_type": content_type})
    if extension in {".xlsx", ".xls", ".csv"}:
        text, tables, metadata = extract_spreadsheet(source, extension)
        return ExtractedContent(text=text, tables=tables, metadata={**metadata, "content_type": content_type})
    if skip_ocr:
        try:
            from PIL import Image

            with Image.open(BytesIO(source.read_bytes())) as image:
                image.verify()
        except Exception as exc:
            raise RuntimeError(f"Image processing failed: {exc}") from exc
        return ExtractedContent(text="", pages=1, metadata={"content_type": content_type, "ocr_skipped": True})

    from backend.app.processing.ocr import ocr_image

    try:
        text = ocr_image(source.read_bytes())
    except Exception as exc:
        raise RuntimeError(f"Image OCR failed: {exc}") from exc
    return ExtractedContent(text=text, pages=1, metadata={"content_type": content_type, "ocr_pages": 1})
