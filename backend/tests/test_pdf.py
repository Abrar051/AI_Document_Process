import pymupdf as fitz

from backend.app.processing import pdf


def test_extracts_text_from_multipage_digital_pdf(tmp_path):
    path = tmp_path / "digital.pdf"
    document = fitz.open()
    for text in ("Invoice 42", "Total 19.95"):
        page = document.new_page()
        page.insert_text((72, 72), text)
    document.save(path)
    document.close()

    text, pages, stats = pdf.extract_pdf(path)

    assert pages == 2
    assert "Invoice 42" in text and "Total 19.95" in text
    assert stats == {"digital_pages": 2, "ocr_pages": 0}


def test_scanned_pages_are_routed_to_ocr(tmp_path, monkeypatch):
    path = tmp_path / "scan.pdf"
    document = fitz.open()
    document.new_page()
    document.save(path)
    document.close()
    monkeypatch.setattr(pdf, "ocr_image", lambda _: "Recognized invoice")

    text, pages, stats = pdf.extract_pdf(path)

    assert pages == 1
    assert "Recognized invoice" in text
    assert stats == {"digital_pages": 0, "ocr_pages": 1}


def test_pdf_page_limit_is_enforced(tmp_path):
    path = tmp_path / "two-pages.pdf"
    document = fitz.open()
    document.new_page()
    document.new_page()
    document.save(path)
    document.close()

    try:
        pdf.extract_pdf(path, max_pages=1)
    except pdf.PdfProcessingError as exc:
        assert "limit is 1" in str(exc)
    else:
        raise AssertionError("Expected page limit failure")