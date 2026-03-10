from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ClipboardContent:
    content_type: str  # "text", "image", "file", "html"
    data: bytes

    @property
    def hash(self) -> str:
        return hashlib.sha256(
            f"{self.content_type}:".encode() + self.data
        ).hexdigest()


class ClipboardBackend(ABC):
    @abstractmethod
    def read(self) -> ClipboardContent | None:
        ...

    @abstractmethod
    def write(self, content: ClipboardContent) -> None:
        ...
