from io import BytesIO

from PIL import Image, ImageEnhance, ImageFilter, ImageOps


class OcrUnavailable(RuntimeError):
    pass


def preprocess_image(image_bytes: bytes) -> bytes:
    """Normalize contrast and remove light noise before OCR."""
    with Image.open(BytesIO(image_bytes)) as source:
        image = ImageOps.grayscale(source)
        image = ImageOps.autocontrast(image)
        image = ImageEnhance.Contrast(image).enhance(1.35)
        image = image.filter(ImageFilter.MedianFilter(size=3))
        output = BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()


def ocr_image(image_bytes: bytes) -> str:
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:
        raise OcrUnavailable("OCR is unavailable; install the 'ocr' optional dependencies.") from exc

    image = preprocess_image(image_bytes)
    engine = RapidOCR()
    result, _ = engine(image)
    return "\n".join(str(item[1]) for item in (result or []) if len(item) > 1 and item[1])