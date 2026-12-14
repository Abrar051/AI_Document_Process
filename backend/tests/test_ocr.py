import pytest

from backend.app.processing.ocr import OcrUnavailable, ocr_image, preprocess_image


def test_preprocessing_returns_grayscale_png():
    from PIL import Image
    from io import BytesIO

    source = BytesIO()
    Image.new("RGB", (32, 24), "white").save(source, format="JPEG")

    result = preprocess_image(source.getvalue())
    with Image.open(BytesIO(result)) as processed:
        assert processed.mode == "L"
        assert processed.format == "PNG"


def test_missing_ocr_dependency_is_clear(monkeypatch):
    import builtins

    original_import = builtins.__import__

    def import_without_rapidocr(name, *args, **kwargs):
        if name == "rapidocr_onnxruntime":
            raise ImportError("not installed")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_rapidocr)
    with pytest.raises(OcrUnavailable):
        ocr_image(b"unused")