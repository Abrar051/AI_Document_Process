import base64
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx

from backend.app.config import Settings
from backend.app.extraction.providers.base import DocumentAttachment
from backend.app.extraction.providers.openai_compatible import OpenAICompatibleProvider

VISION_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
CONVERT_IMAGE_EXTENSIONS = {".bmp", ".tif", ".tiff"}
PARSED_DOCUMENT_EXTENSIONS = {".pdf"}
USER_DATA_EXTENSIONS = {".csv", ".xls", ".xlsx"}

FILE_PARSING_PURPOSE = "text_recognition"
USER_DATA_PURPOSE = "user_data"
FILE_RETENTION_SECONDS = "3600"


class DeepSeekProvider(OpenAICompatibleProvider):
    """DeepSeek provider with multimodal/file input support.

    Images are sent inline as base64 image content. PDFs and spreadsheets are
    uploaded to the DeepSeek Files API and referenced by file id in chat
    completions. Text-only calls continue to use ``complete_json``.
    """

    supports_attachments = True

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 120.0) -> None:
        super().__init__("deepseek", base_url, api_key, model, timeout=timeout)

    def complete_json_with_attachment(self, prompt: str, attachment: DocumentAttachment) -> dict[str, Any]:
        extension = Path(attachment.filename).suffix.lower()
        if extension in VISION_IMAGE_EXTENSIONS:
            content = _image_content(prompt, attachment.data, _image_mime(extension))
            return self._chat_json(content)
        if extension in CONVERT_IMAGE_EXTENSIONS:
            content = _image_content(prompt, _convert_to_png(attachment.data), "image/png")
            return self._chat_json(content)
        if extension in PARSED_DOCUMENT_EXTENSIONS:
            purpose = FILE_PARSING_PURPOSE
        elif extension in USER_DATA_EXTENSIONS:
            purpose = USER_DATA_PURPOSE
        else:
            raise ValueError(f"Unsupported attachment type for DeepSeek: {extension or 'unknown'}")
        file_id = self._upload_file(attachment, purpose)
        content = [
            {"type": "file", "file_id": file_id},
            {"type": "text", "text": prompt},
        ]
        return self._chat_json(content)

    def _upload_file(self, attachment: DocumentAttachment, purpose: str) -> str:
        # The DeepSeek Files API requires the purpose field before the file field.
        fields: list[tuple[str, Any]] = [
            ("purpose", (None, purpose)),
            ("expires_after[anchor]", (None, "created_at")),
            ("expires_after[seconds]", (None, FILE_RETENTION_SECONDS)),
            (
                "file",
                (
                    attachment.filename,
                    attachment.data,
                    attachment.content_type or "application/octet-stream",
                ),
            ),
        ]
        response = httpx.post(
            f"{self.base_url}/files",
            headers={"Authorization": f"Bearer {self.api_key}"},
            files=fields,
            timeout=180.0,
        )
        response.raise_for_status()
        payload = response.json()
        file_id = payload.get("id")
        if not file_id:
            raise RuntimeError("DeepSeek file upload did not return a file id.")
        return str(file_id)


def create(settings: Settings) -> DeepSeekProvider:
    if not settings.deepseek_api_key:
        raise ValueError("DEEPSEEK_API_KEY is required for DeepSeek.")
    return DeepSeekProvider(settings.deepseek_base_url, settings.deepseek_api_key, settings.deepseek_model)


def _image_mime(extension: str) -> str:
    if extension in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if extension == ".gif":
        return "image/gif"
    if extension == ".webp":
        return "image/webp"
    return "image/png"


def _image_content(prompt: str, data: bytes, mime: str) -> list[dict[str, Any]]:
    encoded = base64.b64encode(data).decode("ascii")
    return [
        {"type": "text", "text": prompt},
        {
            "type": "image_url",
            "image_url": {"url": f"data:{mime};base64,{encoded}", "detail": "high"},
        },
    ]


def _convert_to_png(data: bytes) -> bytes:
    from PIL import Image

    try:
        with Image.open(BytesIO(data)) as image:
            frame = image.convert("RGB")
            output = BytesIO()
            frame.save(output, format="PNG")
            return output.getvalue()
    except Exception as exc:
        raise ValueError(f"Unable to convert image for DeepSeek: {exc}") from exc
