from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


DEFAULT_CONFIG_DIR = Path.home() / ".copy-sync"


@dataclass
class Config:
    config_dir: Path = field(default_factory=lambda: DEFAULT_CONFIG_DIR)
    device_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    azure_connection_string: str = ""
    poll_interval_ms: int = 500
    max_content_size_kb: int = 10240
    content_types: list[str] = field(
        default_factory=lambda: ["text", "image", "file", "html"]
    )

    @property
    def config_file(self) -> Path:
        return self.config_dir / "config.yaml"

    def load(self) -> None:
        if not self.config_file.exists():
            return
        data: dict[str, Any] = yaml.safe_load(self.config_file.read_text()) or {}
        if "device_id" in data:
            self.device_id = data["device_id"]
        if "azure_connection_string" in data:
            self.azure_connection_string = data["azure_connection_string"]
        if "poll_interval_ms" in data:
            self.poll_interval_ms = data["poll_interval_ms"]
        if "max_content_size_kb" in data:
            self.max_content_size_kb = data["max_content_size_kb"]
        if "content_types" in data:
            self.content_types = data["content_types"]

    def save(self) -> None:
        self.config_dir.mkdir(parents=True, exist_ok=True)
        data = {
            "device_id": self.device_id,
            "azure_connection_string": self.azure_connection_string,
            "poll_interval_ms": self.poll_interval_ms,
            "max_content_size_kb": self.max_content_size_kb,
            "content_types": self.content_types,
        }
        self.config_file.write_text(yaml.dump(data, default_flow_style=False))
