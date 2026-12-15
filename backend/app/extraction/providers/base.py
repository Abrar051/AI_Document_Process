from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DocumentAttachment:
    filename: str
    content_type: str
    data: bytes


class LLMProvider(ABC):
    name: str
    supports_attachments: bool = False

    @abstractmethod
    def complete_json(self, prompt: str) -> dict[str, Any]:
        raise NotImplementedError

    def complete_json_with_attachment(self, prompt: str, attachment: DocumentAttachment) -> dict[str, Any]:
        raise NotImplementedError(f"{self.name} does not support document attachments.")
