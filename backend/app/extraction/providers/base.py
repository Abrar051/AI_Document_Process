from abc import ABC, abstractmethod
from typing import Any


class LLMProvider(ABC):
    name: str

    @abstractmethod
    def complete_json(self, prompt: str) -> dict[str, Any]:
        raise NotImplementedError