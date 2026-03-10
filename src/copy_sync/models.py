from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ContentType(Enum):
    TEXT = "text"
    IMAGE = "image"
    FILE = "file"
    HTML = "html"


@dataclass
class ClipboardMessage:
    device_id: str
    content_type: ContentType
    payload: str  # base64-encoded content or blob URL
    is_blob: bool = False
    v: int = 1
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "v": self.v,
            "device_id": self.device_id,
            "content_type": self.content_type.value,
            "payload": self.payload,
            "is_blob": self.is_blob,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ClipboardMessage:
        return cls(
            device_id=data["device_id"],
            content_type=ContentType(data["content_type"]),
            payload=data["payload"],
            is_blob=data.get("is_blob", False),
            v=data.get("v", 1),
            timestamp=data.get("timestamp", time.time()),
        )
