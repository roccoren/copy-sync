# copy-sync Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a cross-platform clipboard sync daemon that monitors the local clipboard and syncs all content types (text, images, files, HTML) between 3+ machines via Azure Storage Queue, packaged as a standalone executable with GitHub Actions CI/CD.

**Architecture:** Polling-based clipboard monitor (500ms) with per-device Azure Storage Queues for fan-out. Large content (>64KB) goes to Blob Storage with a reference in the queue message. Device registry is a shared JSON blob. Echo loops prevented via thread-local suppression flag.

**Tech Stack:** Python 3.11+, pyperclip, azure-storage-queue, azure-storage-blob, pyyaml, pyobjc-framework-Cocoa (macOS), pywin32 (Windows), PyInstaller, GitHub Actions

**Design doc:** `docs/plans/2026-03-10-copy-sync-design.md`

---

### Task 1: Project Scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `src/copy_sync/__init__.py`
- Create: `src/copy_sync/__main__.py`
- Create: `src/copy_sync/clipboard/__init__.py`
- Create: `tests/__init__.py`
- Create: `.gitignore`

**Step 1: Create pyproject.toml**

```toml
[build-system]
requires = ["setuptools>=68.0", "setuptools-scm"]
build-backend = "setuptools.backends._legacy:_Backend"

[project]
name = "copy-sync"
version = "0.1.0"
description = "Cross-platform clipboard sync via Azure Storage Queue"
requires-python = ">=3.11"
dependencies = [
    "pyperclip>=1.8.2",
    "azure-storage-queue>=12.9.0",
    "azure-storage-blob>=12.19.0",
    "pyyaml>=6.0",
]

[project.optional-dependencies]
macos = ["pyobjc-framework-Cocoa>=10.0"]
windows = ["pywin32>=306"]
dev = [
    "pytest>=8.0",
    "pytest-mock>=3.12",
]
build = ["pyinstaller>=6.0"]

[project.scripts]
copy-sync = "copy_sync.__main__:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

**Step 2: Create src/copy_sync/__init__.py**

```python
"""copy-sync: Cross-platform clipboard sync via Azure Storage Queue."""

__version__ = "0.1.0"
```

**Step 3: Create src/copy_sync/__main__.py (minimal stub)**

```python
"""CLI entry point for copy-sync."""

import sys


def main() -> int:
    print(f"copy-sync v0.1.0")
    print("Usage: copy-sync [init|start|status|devices|unregister]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

**Step 4: Create empty init files**

- `src/copy_sync/clipboard/__init__.py` — empty
- `tests/__init__.py` — empty

**Step 5: Create .gitignore**

```
__pycache__/
*.py[cod]
*.egg-info/
dist/
build/
.eggs/
*.spec
.venv/
venv/
.pytest_cache/
.mypy_cache/
*.exe
```

**Step 6: Verify project installs**

Run: `pip install -e ".[dev]"` (or `uv pip install -e ".[dev]"`)
Expected: Clean install, `copy-sync` command available

**Step 7: Run entry point**

Run: `python -m copy_sync`
Expected: Prints version and usage

**Step 8: Commit**

```bash
git add -A
git commit -m "feat: project scaffolding with pyproject.toml and entry point"
```

---

### Task 2: Data Models

**Files:**
- Create: `src/copy_sync/models.py`
- Create: `tests/test_models.py`

**Step 1: Write the failing test**

```python
"""Tests for data models."""

import time
from copy_sync.models import ClipboardMessage, ContentType


class TestContentType:
    def test_text_value(self):
        assert ContentType.TEXT.value == "text"

    def test_image_value(self):
        assert ContentType.IMAGE.value == "image"

    def test_file_value(self):
        assert ContentType.FILE.value == "file"

    def test_html_value(self):
        assert ContentType.HTML.value == "html"


class TestClipboardMessage:
    def test_create_text_message(self):
        msg = ClipboardMessage(
            device_id="test-device-1",
            content_type=ContentType.TEXT,
            payload="hello world",
        )
        assert msg.device_id == "test-device-1"
        assert msg.content_type == ContentType.TEXT
        assert msg.payload == "hello world"
        assert msg.is_blob is False
        assert msg.v == 1
        assert isinstance(msg.timestamp, float)

    def test_create_blob_message(self):
        msg = ClipboardMessage(
            device_id="test-device-2",
            content_type=ContentType.IMAGE,
            payload="https://blob.storage/container/image.png",
            is_blob=True,
        )
        assert msg.is_blob is True
        assert msg.content_type == ContentType.IMAGE

    def test_to_dict(self):
        msg = ClipboardMessage(
            device_id="dev-1",
            content_type=ContentType.TEXT,
            payload="test",
            timestamp=1710000000.0,
        )
        d = msg.to_dict()
        assert d == {
            "v": 1,
            "device_id": "dev-1",
            "content_type": "text",
            "payload": "test",
            "is_blob": False,
            "timestamp": 1710000000.0,
        }

    def test_from_dict(self):
        d = {
            "v": 1,
            "device_id": "dev-1",
            "content_type": "text",
            "payload": "test",
            "is_blob": False,
            "timestamp": 1710000000.0,
        }
        msg = ClipboardMessage.from_dict(d)
        assert msg.device_id == "dev-1"
        assert msg.content_type == ContentType.TEXT
        assert msg.payload == "test"

    def test_roundtrip(self):
        original = ClipboardMessage(
            device_id="dev-x",
            content_type=ContentType.FILE,
            payload="/path/to/file.txt",
            is_blob=False,
            timestamp=1710000000.5,
        )
        restored = ClipboardMessage.from_dict(original.to_dict())
        assert restored.device_id == original.device_id
        assert restored.content_type == original.content_type
        assert restored.payload == original.payload
        assert restored.is_blob == original.is_blob
        assert restored.timestamp == original.timestamp
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_models.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'copy_sync.models'`

**Step 3: Write implementation**

```python
"""Data models for clipboard sync messages."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ContentType(Enum):
    """Supported clipboard content types."""

    TEXT = "text"
    IMAGE = "image"
    FILE = "file"
    HTML = "html"


@dataclass
class ClipboardMessage:
    """A clipboard sync message sent between devices via Azure Storage Queue."""

    device_id: str
    content_type: ContentType
    payload: str  # base64-encoded content or blob URL
    is_blob: bool = False
    v: int = 1
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dict for JSON encoding."""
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
        """Deserialize from dict."""
        return cls(
            device_id=data["device_id"],
            content_type=ContentType(data["content_type"]),
            payload=data["payload"],
            is_blob=data.get("is_blob", False),
            v=data.get("v", 1),
            timestamp=data.get("timestamp", time.time()),
        )
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_models.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add src/copy_sync/models.py tests/test_models.py
git commit -m "feat: add ClipboardMessage and ContentType data models"
```

---

### Task 3: Config Module

**Files:**
- Create: `src/copy_sync/config.py`
- Create: `tests/test_config.py`

**Step 1: Write the failing test**

```python
"""Tests for config module."""

import os
from pathlib import Path
from unittest.mock import patch

import yaml

from copy_sync.config import Config, DEFAULT_CONFIG_DIR


class TestConfig:
    def test_default_values(self, tmp_path):
        config = Config(config_dir=tmp_path)
        assert config.poll_interval_ms == 500
        assert config.max_content_size_kb == 10240
        assert config.content_types == ["text", "image", "file", "html"]
        assert config.azure_connection_string == ""

    def test_device_id_auto_generated(self, tmp_path):
        config = Config(config_dir=tmp_path)
        assert config.device_id != ""
        assert len(config.device_id) == 36  # UUID format

    def test_device_id_persisted(self, tmp_path):
        config1 = Config(config_dir=tmp_path)
        config1.save()
        config2 = Config(config_dir=tmp_path)
        config2.load()
        assert config1.device_id == config2.device_id

    def test_save_creates_config_file(self, tmp_path):
        config = Config(config_dir=tmp_path)
        config.azure_connection_string = "test-conn-string"
        config.save()
        config_file = tmp_path / "config.yaml"
        assert config_file.exists()
        data = yaml.safe_load(config_file.read_text())
        assert data["azure_connection_string"] == "test-conn-string"

    def test_load_reads_config_file(self, tmp_path):
        config_file = tmp_path / "config.yaml"
        config_file.write_text(
            yaml.dump(
                {
                    "device_id": "my-device",
                    "azure_connection_string": "loaded-conn",
                    "poll_interval_ms": 1000,
                    "max_content_size_kb": 5120,
                    "content_types": ["text"],
                }
            )
        )
        config = Config(config_dir=tmp_path)
        config.load()
        assert config.device_id == "my-device"
        assert config.azure_connection_string == "loaded-conn"
        assert config.poll_interval_ms == 1000
        assert config.content_types == ["text"]

    def test_load_missing_file_uses_defaults(self, tmp_path):
        config = Config(config_dir=tmp_path)
        config.load()  # should not raise
        assert config.poll_interval_ms == 500

    def test_config_dir_created_on_save(self, tmp_path):
        nested = tmp_path / "sub" / "dir"
        config = Config(config_dir=nested)
        config.save()
        assert nested.exists()
        assert (nested / "config.yaml").exists()

    def test_default_config_dir(self):
        """Default config dir is ~/.copy-sync."""
        expected = Path.home() / ".copy-sync"
        assert DEFAULT_CONFIG_DIR == expected
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError`

**Step 3: Write implementation**

```python
"""Configuration management for copy-sync."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


DEFAULT_CONFIG_DIR = Path.home() / ".copy-sync"


@dataclass
class Config:
    """copy-sync configuration, persisted as YAML."""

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
        """Load config from YAML file. Uses defaults if file doesn't exist."""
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
        """Save config to YAML file. Creates directory if needed."""
        self.config_dir.mkdir(parents=True, exist_ok=True)
        data = {
            "device_id": self.device_id,
            "azure_connection_string": self.azure_connection_string,
            "poll_interval_ms": self.poll_interval_ms,
            "max_content_size_kb": self.max_content_size_kb,
            "content_types": self.content_types,
        }
        self.config_file.write_text(yaml.dump(data, default_flow_style=False))
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_config.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add src/copy_sync/config.py tests/test_config.py
git commit -m "feat: add Config module with YAML persistence"
```

---

### Task 4: Abstract Clipboard Interface + Platform Factory

**Files:**
- Create: `src/copy_sync/clipboard/base.py`
- Modify: `src/copy_sync/clipboard/__init__.py`
- Create: `tests/test_clipboard_base.py`

**Step 1: Write the failing test**

```python
"""Tests for abstract clipboard interface and factory."""

import platform
from unittest.mock import patch

from copy_sync.clipboard.base import ClipboardBackend, ClipboardContent


class TestClipboardContent:
    def test_text_content(self):
        content = ClipboardContent(content_type="text", data=b"hello")
        assert content.content_type == "text"
        assert content.data == b"hello"
        assert content.hash != ""

    def test_same_content_same_hash(self):
        c1 = ClipboardContent(content_type="text", data=b"hello")
        c2 = ClipboardContent(content_type="text", data=b"hello")
        assert c1.hash == c2.hash

    def test_different_content_different_hash(self):
        c1 = ClipboardContent(content_type="text", data=b"hello")
        c2 = ClipboardContent(content_type="text", data=b"world")
        assert c1.hash != c2.hash

    def test_empty_content(self):
        content = ClipboardContent(content_type="text", data=b"")
        assert content.data == b""

    def test_image_content(self):
        content = ClipboardContent(content_type="image", data=b"\x89PNG\r\n")
        assert content.content_type == "image"


class TestClipboardBackend:
    def test_is_abstract(self):
        """Cannot instantiate ClipboardBackend directly."""
        import pytest

        with pytest.raises(TypeError):
            ClipboardBackend()

    def test_subclass_must_implement_read(self):
        class Incomplete(ClipboardBackend):
            def write(self, content: ClipboardContent) -> None:
                pass

        import pytest

        with pytest.raises(TypeError):
            Incomplete()


class TestGetClipboardBackend:
    @patch("platform.system", return_value="Darwin")
    def test_macos_returns_macos_backend(self, _mock):
        from copy_sync.clipboard import get_clipboard_backend

        backend = get_clipboard_backend()
        from copy_sync.clipboard.macos import MacOSClipboard

        assert isinstance(backend, MacOSClipboard)

    @patch("platform.system", return_value="Windows")
    def test_windows_returns_windows_backend(self, _mock):
        from copy_sync.clipboard import get_clipboard_backend

        backend = get_clipboard_backend()
        from copy_sync.clipboard.windows import WindowsClipboard

        assert isinstance(backend, WindowsClipboard)

    @patch("platform.system", return_value="Linux")
    def test_unsupported_raises(self, _mock):
        import pytest
        from copy_sync.clipboard import get_clipboard_backend

        with pytest.raises(NotImplementedError, match="Linux"):
            get_clipboard_backend()
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_clipboard_base.py -v`
Expected: FAIL

**Step 3: Write implementation — base.py**

```python
"""Abstract clipboard interface."""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ClipboardContent:
    """Represents clipboard content with type and raw bytes."""

    content_type: str  # "text", "image", "file", "html"
    data: bytes

    @property
    def hash(self) -> str:
        """SHA-256 hash of content for change detection."""
        return hashlib.sha256(
            f"{self.content_type}:{self.data}".encode()
            if isinstance(self.data, str)
            else f"{self.content_type}:".encode() + self.data
        ).hexdigest()


class ClipboardBackend(ABC):
    """Abstract base class for platform-specific clipboard operations."""

    @abstractmethod
    def read(self) -> ClipboardContent | None:
        """Read current clipboard content. Returns None if clipboard is empty."""
        ...

    @abstractmethod
    def write(self, content: ClipboardContent) -> None:
        """Write content to clipboard."""
        ...
```

**Step 4: Write implementation — macos.py (stub)**

Create: `src/copy_sync/clipboard/macos.py`

```python
"""macOS clipboard backend using pyperclip (text) and NSPasteboard (images/files)."""

from __future__ import annotations

import base64
import platform
import sys

import pyperclip

from copy_sync.clipboard.base import ClipboardBackend, ClipboardContent


class MacOSClipboard(ClipboardBackend):
    """macOS clipboard backend.

    Uses pyperclip for text. Image/file/HTML support uses AppKit.NSPasteboard
    when pyobjc is available, otherwise falls back to text-only.
    """

    def __init__(self) -> None:
        self._pasteboard = None
        try:
            from AppKit import NSPasteboard

            self._pasteboard = NSPasteboard.generalPasteboard()
        except ImportError:
            pass  # pyobjc not installed — text-only mode

    def read(self) -> ClipboardContent | None:
        """Read clipboard content, trying rich types first."""
        if self._pasteboard is not None:
            content = self._read_rich()
            if content is not None:
                return content
        # Fallback to text
        text = pyperclip.paste()
        if text:
            return ClipboardContent(content_type="text", data=text.encode("utf-8"))
        return None

    def _read_rich(self) -> ClipboardContent | None:
        """Read image/HTML/file from NSPasteboard."""
        from AppKit import (
            NSPasteboard,
            NSPasteboardTypePNG,
            NSPasteboardTypeHTML,
            NSFilenamesPboardType,
        )

        pb = self._pasteboard
        types = pb.types()

        # Check for image
        if NSPasteboardTypePNG in types:
            data = pb.dataForType_(NSPasteboardTypePNG)
            if data:
                return ClipboardContent(
                    content_type="image", data=bytes(data)
                )

        # Check for HTML
        if NSPasteboardTypeHTML in types:
            html = pb.stringForType_(NSPasteboardTypeHTML)
            if html:
                return ClipboardContent(
                    content_type="html", data=html.encode("utf-8")
                )

        # Check for files
        if NSFilenamesPboardType in types:
            filenames = pb.propertyListForType_(NSFilenamesPboardType)
            if filenames:
                file_list = "\n".join(filenames)
                return ClipboardContent(
                    content_type="file", data=file_list.encode("utf-8")
                )

        return None

    def write(self, content: ClipboardContent) -> None:
        """Write content to clipboard."""
        if content.content_type == "text":
            pyperclip.copy(content.data.decode("utf-8"))
        elif self._pasteboard is not None:
            self._write_rich(content)
        else:
            # No pyobjc — only text supported
            if content.content_type in ("html", "file"):
                pyperclip.copy(content.data.decode("utf-8"))

    def _write_rich(self, content: ClipboardContent) -> None:
        """Write image/HTML/file to NSPasteboard."""
        from AppKit import (
            NSPasteboard,
            NSPasteboardTypePNG,
            NSPasteboardTypeHTML,
            NSFilenamesPboardType,
        )
        from Foundation import NSData, NSArray

        pb = self._pasteboard
        pb.clearContents()

        if content.content_type == "image":
            data = NSData.dataWithBytes_length_(content.data, len(content.data))
            pb.setData_forType_(data, NSPasteboardTypePNG)
        elif content.content_type == "html":
            pb.setString_forType_(
                content.data.decode("utf-8"), NSPasteboardTypeHTML
            )
        elif content.content_type == "file":
            filenames = content.data.decode("utf-8").split("\n")
            arr = NSArray.arrayWithArray_(filenames)
            pb.setPropertyList_forType_(arr, NSFilenamesPboardType)
```

**Step 5: Write implementation — windows.py (stub)**

Create: `src/copy_sync/clipboard/windows.py`

```python
"""Windows clipboard backend using pyperclip (text) and win32clipboard (images/files)."""

from __future__ import annotations

import pyperclip

from copy_sync.clipboard.base import ClipboardBackend, ClipboardContent


class WindowsClipboard(ClipboardBackend):
    """Windows clipboard backend.

    Uses pyperclip for text. Image/file/HTML support uses win32clipboard
    when pywin32 is available, otherwise falls back to text-only.
    """

    def __init__(self) -> None:
        self._has_win32 = False
        try:
            import win32clipboard  # noqa: F401

            self._has_win32 = True
        except ImportError:
            pass  # pywin32 not installed — text-only mode

    def read(self) -> ClipboardContent | None:
        """Read clipboard content, trying rich types first."""
        if self._has_win32:
            content = self._read_rich()
            if content is not None:
                return content
        # Fallback to text
        text = pyperclip.paste()
        if text:
            return ClipboardContent(content_type="text", data=text.encode("utf-8"))
        return None

    def _read_rich(self) -> ClipboardContent | None:
        """Read image/HTML/file from Win32 clipboard."""
        import win32clipboard
        import win32con

        try:
            win32clipboard.OpenClipboard()

            # Check for DIB (image)
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_DIB):
                data = win32clipboard.GetClipboardData(win32con.CF_DIB)
                if data:
                    return ClipboardContent(content_type="image", data=bytes(data))

            # Check for HTML
            cf_html = win32clipboard.RegisterClipboardFormat("HTML Format")
            if win32clipboard.IsClipboardFormatAvailable(cf_html):
                data = win32clipboard.GetClipboardData(cf_html)
                if data:
                    return ClipboardContent(
                        content_type="html",
                        data=data if isinstance(data, bytes) else data.encode("utf-8"),
                    )

            # Check for file drop
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_HDROP):
                data = win32clipboard.GetClipboardData(win32con.CF_HDROP)
                if data:
                    file_list = "\n".join(data)
                    return ClipboardContent(
                        content_type="file", data=file_list.encode("utf-8")
                    )

        except Exception:
            pass
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass

        return None

    def write(self, content: ClipboardContent) -> None:
        """Write content to clipboard."""
        if content.content_type == "text":
            pyperclip.copy(content.data.decode("utf-8"))
        elif self._has_win32:
            self._write_rich(content)
        else:
            if content.content_type in ("html", "file"):
                pyperclip.copy(content.data.decode("utf-8"))

    def _write_rich(self, content: ClipboardContent) -> None:
        """Write image/HTML/file to Win32 clipboard."""
        import win32clipboard
        import win32con

        try:
            win32clipboard.OpenClipboard()
            win32clipboard.EmptyClipboard()

            if content.content_type == "image":
                win32clipboard.SetClipboardData(win32con.CF_DIB, content.data)
            elif content.content_type == "html":
                cf_html = win32clipboard.RegisterClipboardFormat("HTML Format")
                win32clipboard.SetClipboardData(cf_html, content.data)
            elif content.content_type == "file":
                # File drop requires special HDROP format — fallback to text
                pyperclip.copy(content.data.decode("utf-8"))

        except Exception:
            pass
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass
```

**Step 6: Write implementation — clipboard/__init__.py (factory)**

```python
"""Platform-specific clipboard backend factory."""

from __future__ import annotations

import platform

from copy_sync.clipboard.base import ClipboardBackend, ClipboardContent


def get_clipboard_backend() -> ClipboardBackend:
    """Return the clipboard backend for the current platform."""
    system = platform.system()
    if system == "Darwin":
        from copy_sync.clipboard.macos import MacOSClipboard

        return MacOSClipboard()
    elif system == "Windows":
        from copy_sync.clipboard.windows import WindowsClipboard

        return WindowsClipboard()
    else:
        raise NotImplementedError(
            f"{system} is not supported. Only macOS and Windows are supported."
        )


__all__ = ["ClipboardBackend", "ClipboardContent", "get_clipboard_backend"]
```

**Step 7: Run tests**

Run: `pytest tests/test_clipboard_base.py -v`
Expected: All PASS (platform-detection tests mock `platform.system`)

Note: On Linux dev machines, the `get_clipboard_backend()` tests that mock Darwin/Windows will import the stub classes which may fail if pyobjc/pywin32 are not installed. The test for the current unsupported platform (Linux) should pass. The Darwin/Windows tests may be skipped on CI Linux runners — mark them with `pytest.mark.skipif` if needed during implementation.

**Step 8: Commit**

```bash
git add src/copy_sync/clipboard/ tests/test_clipboard_base.py
git commit -m "feat: add abstract clipboard interface with macOS and Windows backends"
```

---

### Task 5: Clipboard Monitor (polling + change detection)

**Files:**
- Create: `src/copy_sync/monitor.py`
- Create: `tests/test_monitor.py`

**Step 1: Write the failing test**

```python
"""Tests for ClipboardMonitor."""

import threading
import time
from unittest.mock import MagicMock, patch

from copy_sync.clipboard.base import ClipboardContent
from copy_sync.monitor import ClipboardMonitor


class TestClipboardMonitor:
    def _make_content(self, text: str) -> ClipboardContent:
        return ClipboardContent(content_type="text", data=text.encode("utf-8"))

    def test_detects_change(self):
        backend = MagicMock()
        backend.read.side_effect = [
            self._make_content("first"),
            self._make_content("second"),
        ]
        changes = []
        monitor = ClipboardMonitor(backend=backend, poll_interval=0.01)
        monitor.on_change(lambda c: changes.append(c))
        monitor.start()
        time.sleep(0.1)
        monitor.stop()
        # Should detect at least the initial content + change
        assert len(changes) >= 1

    def test_no_callback_on_same_content(self):
        backend = MagicMock()
        same = self._make_content("same")
        backend.read.return_value = same
        changes = []
        monitor = ClipboardMonitor(backend=backend, poll_interval=0.01)
        monitor.on_change(lambda c: changes.append(c))
        monitor.start()
        time.sleep(0.1)
        monitor.stop()
        # Only one callback for initial detection, not repeated
        assert len(changes) == 1

    def test_suppression_skips_one_change(self):
        backend = MagicMock()
        contents = [
            self._make_content("original"),
            self._make_content("from_sync"),  # should be suppressed
            self._make_content("from_sync"),  # same, no callback
            self._make_content("user_copy"),  # should trigger
        ]
        call_count = 0
        backend.read.side_effect = contents + [self._make_content("user_copy")] * 100

        changes = []
        monitor = ClipboardMonitor(backend=backend, poll_interval=0.01)
        monitor.on_change(lambda c: changes.append(c))
        monitor.start()
        time.sleep(0.05)
        monitor.suppress_next()
        time.sleep(0.15)
        monitor.stop()
        # "original" triggers, "from_sync" suppressed, "user_copy" triggers
        content_texts = [c.data.decode() for c in changes]
        assert "original" in content_texts
        assert "user_copy" in content_texts

    def test_stop_halts_polling(self):
        backend = MagicMock()
        backend.read.return_value = self._make_content("test")
        monitor = ClipboardMonitor(backend=backend, poll_interval=0.01)
        monitor.start()
        time.sleep(0.05)
        monitor.stop()
        count_after_stop = backend.read.call_count
        time.sleep(0.05)
        assert backend.read.call_count == count_after_stop  # no more calls

    def test_empty_clipboard_no_crash(self):
        backend = MagicMock()
        backend.read.return_value = None
        changes = []
        monitor = ClipboardMonitor(backend=backend, poll_interval=0.01)
        monitor.on_change(lambda c: changes.append(c))
        monitor.start()
        time.sleep(0.05)
        monitor.stop()
        assert len(changes) == 0
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_monitor.py -v`
Expected: FAIL

**Step 3: Write implementation**

```python
"""Clipboard monitor — polls clipboard and detects changes."""

from __future__ import annotations

import logging
import threading
from typing import Callable

from copy_sync.clipboard.base import ClipboardBackend, ClipboardContent

logger = logging.getLogger(__name__)


class ClipboardMonitor:
    """Polls clipboard at a fixed interval, fires callbacks on change."""

    def __init__(
        self,
        backend: ClipboardBackend,
        poll_interval: float = 0.5,
    ) -> None:
        self._backend = backend
        self._poll_interval = poll_interval
        self._last_hash: str | None = None
        self._callbacks: list[Callable[[ClipboardContent], None]] = []
        self._running = False
        self._thread: threading.Thread | None = None
        self._suppress = threading.Event()

    def on_change(self, callback: Callable[[ClipboardContent], None]) -> None:
        """Register a callback for clipboard changes."""
        self._callbacks.append(callback)

    def suppress_next(self) -> None:
        """Suppress the next detected clipboard change (echo loop prevention)."""
        self._suppress.set()

    def start(self) -> None:
        """Start polling in a background thread."""
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop polling."""
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _poll_loop(self) -> None:
        """Main polling loop."""
        while self._running:
            try:
                content = self._backend.read()
                if content is not None:
                    current_hash = content.hash
                    if current_hash != self._last_hash:
                        if self._suppress.is_set():
                            self._suppress.clear()
                            self._last_hash = current_hash
                            logger.debug("Suppressed clipboard change (echo)")
                        else:
                            self._last_hash = current_hash
                            self._fire_callbacks(content)
            except Exception:
                logger.exception("Error reading clipboard")
            threading.Event().wait(self._poll_interval)

    def _fire_callbacks(self, content: ClipboardContent) -> None:
        """Notify all registered callbacks."""
        for callback in self._callbacks:
            try:
                callback(content)
            except Exception:
                logger.exception("Error in clipboard change callback")
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_monitor.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add src/copy_sync/monitor.py tests/test_monitor.py
git commit -m "feat: add ClipboardMonitor with polling and echo suppression"
```

---

### Task 6: Clipboard Writer (write + echo suppression)

**Files:**
- Create: `src/copy_sync/writer.py`
- Create: `tests/test_writer.py`

**Step 1: Write the failing test**

```python
"""Tests for ClipboardWriter."""

from unittest.mock import MagicMock

from copy_sync.clipboard.base import ClipboardContent
from copy_sync.monitor import ClipboardMonitor
from copy_sync.writer import ClipboardWriter


class TestClipboardWriter:
    def test_write_calls_backend(self):
        backend = MagicMock()
        monitor = MagicMock(spec=ClipboardMonitor)
        writer = ClipboardWriter(backend=backend, monitor=monitor)
        content = ClipboardContent(content_type="text", data=b"hello")
        writer.write(content)
        backend.write.assert_called_once_with(content)

    def test_write_suppresses_monitor(self):
        backend = MagicMock()
        monitor = MagicMock(spec=ClipboardMonitor)
        writer = ClipboardWriter(backend=backend, monitor=monitor)
        content = ClipboardContent(content_type="text", data=b"hello")
        writer.write(content)
        monitor.suppress_next.assert_called_once()

    def test_write_suppresses_before_writing(self):
        """suppress_next must be called BEFORE backend.write to prevent race."""
        call_order = []
        backend = MagicMock()
        backend.write.side_effect = lambda c: call_order.append("write")
        monitor = MagicMock(spec=ClipboardMonitor)
        monitor.suppress_next.side_effect = lambda: call_order.append("suppress")
        writer = ClipboardWriter(backend=backend, monitor=monitor)
        content = ClipboardContent(content_type="text", data=b"hello")
        writer.write(content)
        assert call_order == ["suppress", "write"]
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_writer.py -v`
Expected: FAIL

**Step 3: Write implementation**

```python
"""Clipboard writer with echo suppression."""

from __future__ import annotations

import logging

from copy_sync.clipboard.base import ClipboardBackend, ClipboardContent
from copy_sync.monitor import ClipboardMonitor

logger = logging.getLogger(__name__)


class ClipboardWriter:
    """Writes content to clipboard, suppressing the monitor to prevent echo loops."""

    def __init__(
        self,
        backend: ClipboardBackend,
        monitor: ClipboardMonitor,
    ) -> None:
        self._backend = backend
        self._monitor = monitor

    def write(self, content: ClipboardContent) -> None:
        """Write content to clipboard. Suppresses the monitor first."""
        self._monitor.suppress_next()
        self._backend.write(content)
        logger.info(
            "Wrote %s content to clipboard (%d bytes)",
            content.content_type,
            len(content.data),
        )
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_writer.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add src/copy_sync/writer.py tests/test_writer.py
git commit -m "feat: add ClipboardWriter with echo suppression"
```

---

### Task 7: QueueManager (Azure Storage Queue + Blob)

**Files:**
- Create: `src/copy_sync/queue.py`
- Create: `tests/test_queue.py`

**Step 1: Write the failing test**

```python
"""Tests for QueueManager."""

import base64
import json
from unittest.mock import MagicMock, patch, PropertyMock

from copy_sync.models import ClipboardMessage, ContentType
from copy_sync.queue import QueueManager


class TestQueueManager:
    def _make_manager(self) -> tuple[QueueManager, MagicMock, MagicMock]:
        queue_service = MagicMock()
        blob_service = MagicMock()
        manager = QueueManager(
            queue_service_client=queue_service,
            blob_container_client=blob_service,
            device_id="device-a",
            max_queue_payload_bytes=64 * 1024,
        )
        return manager, queue_service, blob_service

    def test_send_small_message(self):
        manager, queue_svc, blob_svc = self._make_manager()
        queue_client = MagicMock()
        queue_svc.get_queue_client.return_value = queue_client

        msg = ClipboardMessage(
            device_id="device-a",
            content_type=ContentType.TEXT,
            payload=base64.b64encode(b"hello").decode(),
            timestamp=1710000000.0,
        )
        manager.send_to_device("device-b", msg)

        queue_svc.get_queue_client.assert_called_once_with("queue-device-b")
        queue_client.send_message.assert_called_once()
        # Verify message content
        sent = json.loads(queue_client.send_message.call_args[0][0])
        assert sent["device_id"] == "device-a"
        assert sent["is_blob"] is False

    def test_send_large_message_uses_blob(self):
        manager, queue_svc, blob_svc = self._make_manager()
        queue_client = MagicMock()
        queue_svc.get_queue_client.return_value = queue_client
        blob_client = MagicMock()
        blob_client.url = "https://blob.storage/container/blob-id"
        blob_svc.get_blob_client.return_value = blob_client

        # Create a message with payload > 64KB
        large_payload = base64.b64encode(b"x" * 100_000).decode()
        msg = ClipboardMessage(
            device_id="device-a",
            content_type=ContentType.IMAGE,
            payload=large_payload,
            timestamp=1710000000.0,
        )
        manager.send_to_device("device-b", msg)

        # Should upload to blob
        blob_svc.get_blob_client.assert_called_once()
        blob_client.upload_blob.assert_called_once()

        # Queue message should reference blob
        sent = json.loads(queue_client.send_message.call_args[0][0])
        assert sent["is_blob"] is True
        assert "blob.storage" in sent["payload"]

    def test_receive_message(self):
        manager, queue_svc, blob_svc = self._make_manager()
        queue_client = MagicMock()
        queue_svc.get_queue_client.return_value = queue_client

        # Simulate a message in the queue
        msg_data = {
            "v": 1,
            "device_id": "device-b",
            "content_type": "text",
            "payload": base64.b64encode(b"synced text").decode(),
            "is_blob": False,
            "timestamp": 1710000000.0,
        }
        mock_msg = MagicMock()
        mock_msg.content = json.dumps(msg_data)
        mock_msg.id = "msg-1"
        mock_msg.pop_receipt = "receipt-1"
        queue_client.receive_messages.return_value = [mock_msg]

        result = manager.receive("device-a")
        assert result is not None
        assert result.device_id == "device-b"
        assert result.content_type == ContentType.TEXT
        queue_client.delete_message.assert_called_once_with(mock_msg)

    def test_receive_empty_queue(self):
        manager, queue_svc, blob_svc = self._make_manager()
        queue_client = MagicMock()
        queue_svc.get_queue_client.return_value = queue_client
        queue_client.receive_messages.return_value = []

        result = manager.receive("device-a")
        assert result is None

    def test_receive_blob_message_downloads(self):
        manager, queue_svc, blob_svc = self._make_manager()
        queue_client = MagicMock()
        queue_svc.get_queue_client.return_value = queue_client

        blob_client = MagicMock()
        blob_download = MagicMock()
        blob_download.readall.return_value = base64.b64encode(b"image-data")
        blob_client.download_blob.return_value = blob_download
        blob_svc.get_blob_client.return_value = blob_client

        msg_data = {
            "v": 1,
            "device_id": "device-b",
            "content_type": "image",
            "payload": "blob-ref-123",
            "is_blob": True,
            "timestamp": 1710000000.0,
        }
        mock_msg = MagicMock()
        mock_msg.content = json.dumps(msg_data)
        queue_client.receive_messages.return_value = [mock_msg]

        result = manager.receive("device-a")
        assert result is not None
        assert result.is_blob is False  # resolved to actual payload
        blob_svc.get_blob_client.assert_called_once_with("blob-ref-123")

    def test_ensure_queue_exists(self):
        manager, queue_svc, blob_svc = self._make_manager()
        queue_client = MagicMock()
        queue_svc.get_queue_client.return_value = queue_client
        manager.ensure_queue("device-a")
        queue_client.create_queue.assert_called_once()

    def test_queue_name_format(self):
        assert QueueManager.queue_name_for("my-device-123") == "queue-my-device-123"
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_queue.py -v`
Expected: FAIL

**Step 3: Write implementation**

```python
"""Azure Storage Queue + Blob manager for clipboard sync."""

from __future__ import annotations

import json
import logging
import uuid

from azure.storage.blob import BlobServiceClient, ContainerClient
from azure.storage.queue import QueueServiceClient

from copy_sync.models import ClipboardMessage

logger = logging.getLogger(__name__)

BLOB_CONTAINER_NAME = "copy-sync-blobs"


class QueueManager:
    """Manages Azure Storage Queue operations for clipboard sync."""

    def __init__(
        self,
        queue_service_client: QueueServiceClient,
        blob_container_client: ContainerClient,
        device_id: str,
        max_queue_payload_bytes: int = 64 * 1024,
    ) -> None:
        self._queue_svc = queue_service_client
        self._blob_container = blob_container_client
        self._device_id = device_id
        self._max_payload = max_queue_payload_bytes

    @staticmethod
    def queue_name_for(device_id: str) -> str:
        """Return the queue name for a given device ID."""
        return f"queue-{device_id}"

    def ensure_queue(self, device_id: str) -> None:
        """Ensure a queue exists for the given device. Idempotent."""
        queue_name = self.queue_name_for(device_id)
        queue_client = self._queue_svc.get_queue_client(queue_name)
        try:
            queue_client.create_queue()
            logger.info("Created queue: %s", queue_name)
        except Exception:
            # Queue already exists — OK
            pass

    def send_to_device(self, target_device_id: str, message: ClipboardMessage) -> None:
        """Send a clipboard message to a specific device's queue."""
        serialized = json.dumps(message.to_dict())

        if len(serialized.encode()) > self._max_payload:
            # Upload payload to blob, replace payload with blob reference
            blob_name = f"{self._device_id}/{uuid.uuid4().hex}"
            blob_client = self._blob_container.get_blob_client(blob_name)
            blob_client.upload_blob(message.payload.encode(), overwrite=True)
            message = ClipboardMessage(
                device_id=message.device_id,
                content_type=message.content_type,
                payload=blob_client.url,
                is_blob=True,
                timestamp=message.timestamp,
            )
            serialized = json.dumps(message.to_dict())
            logger.info("Uploaded large payload to blob: %s", blob_name)

        queue_name = self.queue_name_for(target_device_id)
        queue_client = self._queue_svc.get_queue_client(queue_name)
        queue_client.send_message(serialized)
        logger.debug("Sent message to %s", queue_name)

    def receive(self, device_id: str) -> ClipboardMessage | None:
        """Receive and process one message from the device's queue. Returns None if empty."""
        queue_name = self.queue_name_for(device_id)
        queue_client = self._queue_svc.get_queue_client(queue_name)
        messages = queue_client.receive_messages(messages_per_page=1, max_messages=1)

        msg_list = list(messages)
        if not msg_list:
            return None

        raw_msg = msg_list[0]
        data = json.loads(raw_msg.content)
        message = ClipboardMessage.from_dict(data)

        # If blob reference, download actual payload
        if message.is_blob:
            blob_name = message.payload
            # Handle full URL or just blob name
            if "/" in blob_name and "blob.core" in blob_name:
                # Extract blob name from URL
                parts = blob_name.split(BLOB_CONTAINER_NAME + "/")
                blob_name = parts[-1] if len(parts) > 1 else blob_name
            blob_client = self._blob_container.get_blob_client(blob_name)
            payload_bytes = blob_client.download_blob().readall()
            message = ClipboardMessage(
                device_id=message.device_id,
                content_type=message.content_type,
                payload=payload_bytes.decode(),
                is_blob=False,
                timestamp=message.timestamp,
            )
            logger.info("Downloaded blob payload: %s", blob_name)

        queue_client.delete_message(raw_msg)
        logger.debug("Processed and deleted message from %s", queue_name)
        return message


def create_queue_manager(
    connection_string: str,
    device_id: str,
) -> QueueManager:
    """Factory: create a QueueManager from an Azure connection string."""
    queue_svc = QueueServiceClient.from_connection_string(connection_string)
    blob_svc = BlobServiceClient.from_connection_string(connection_string)
    blob_container = blob_svc.get_container_client(BLOB_CONTAINER_NAME)
    try:
        blob_container.create_container()
    except Exception:
        pass  # already exists
    return QueueManager(
        queue_service_client=queue_svc,
        blob_container_client=blob_container,
        device_id=device_id,
    )
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_queue.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add src/copy_sync/queue.py tests/test_queue.py
git commit -m "feat: add QueueManager with Azure Storage Queue and Blob support"
```

---

### Task 8: Device Registry

**Files:**
- Create: `src/copy_sync/registry.py`
- Create: `tests/test_registry.py`

**Step 1: Write the failing test**

```python
"""Tests for DeviceRegistry."""

import json
from unittest.mock import MagicMock

from copy_sync.registry import DeviceRegistry


class TestDeviceRegistry:
    def _make_registry(self) -> tuple[DeviceRegistry, MagicMock]:
        blob_container = MagicMock()
        registry = DeviceRegistry(
            blob_container_client=blob_container,
            device_id="device-a",
        )
        return registry, blob_container

    def test_register_new_device(self):
        registry, blob_container = self._make_registry()
        blob_client = MagicMock()
        blob_container.get_blob_client.return_value = blob_client
        # No existing registry
        blob_client.download_blob.side_effect = Exception("NotFound")

        registry.register()

        blob_client.upload_blob.assert_called_once()
        uploaded = json.loads(blob_client.upload_blob.call_args[0][0])
        assert "device-a" in uploaded["devices"]

    def test_register_existing_device_idempotent(self):
        registry, blob_container = self._make_registry()
        blob_client = MagicMock()
        blob_container.get_blob_client.return_value = blob_client

        existing = json.dumps({"devices": {"device-a": {"name": "old"}}})
        download = MagicMock()
        download.readall.return_value = existing.encode()
        blob_client.download_blob.return_value = download

        registry.register()

        blob_client.upload_blob.assert_called_once()

    def test_register_adds_to_existing_devices(self):
        registry, blob_container = self._make_registry()
        blob_client = MagicMock()
        blob_container.get_blob_client.return_value = blob_client

        existing = json.dumps({"devices": {"device-b": {"name": "other"}}})
        download = MagicMock()
        download.readall.return_value = existing.encode()
        blob_client.download_blob.return_value = download

        registry.register()

        uploaded = json.loads(blob_client.upload_blob.call_args[0][0])
        assert "device-a" in uploaded["devices"]
        assert "device-b" in uploaded["devices"]

    def test_get_other_device_ids(self):
        registry, blob_container = self._make_registry()
        blob_client = MagicMock()
        blob_container.get_blob_client.return_value = blob_client

        existing = json.dumps({
            "devices": {
                "device-a": {},
                "device-b": {},
                "device-c": {},
            }
        })
        download = MagicMock()
        download.readall.return_value = existing.encode()
        blob_client.download_blob.return_value = download

        others = registry.get_other_device_ids()
        assert set(others) == {"device-b", "device-c"}

    def test_get_other_device_ids_empty_registry(self):
        registry, blob_container = self._make_registry()
        blob_client = MagicMock()
        blob_container.get_blob_client.return_value = blob_client
        blob_client.download_blob.side_effect = Exception("NotFound")

        others = registry.get_other_device_ids()
        assert others == []

    def test_unregister(self):
        registry, blob_container = self._make_registry()
        blob_client = MagicMock()
        blob_container.get_blob_client.return_value = blob_client

        existing = json.dumps({
            "devices": {
                "device-a": {},
                "device-b": {},
            }
        })
        download = MagicMock()
        download.readall.return_value = existing.encode()
        blob_client.download_blob.return_value = download

        registry.unregister()

        uploaded = json.loads(blob_client.upload_blob.call_args[0][0])
        assert "device-a" not in uploaded["devices"]
        assert "device-b" in uploaded["devices"]
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_registry.py -v`
Expected: FAIL

**Step 3: Write implementation**

```python
"""Device registry — tracks devices via shared Azure Blob."""

from __future__ import annotations

import json
import logging
import platform
import time

from azure.storage.blob import ContainerClient

logger = logging.getLogger(__name__)

REGISTRY_BLOB_NAME = "device-registry.json"


class DeviceRegistry:
    """Manages device registration via a shared JSON blob in Azure."""

    def __init__(
        self,
        blob_container_client: ContainerClient,
        device_id: str,
    ) -> None:
        self._blob_container = blob_container_client
        self._device_id = device_id

    def _get_blob_client(self):
        return self._blob_container.get_blob_client(REGISTRY_BLOB_NAME)

    def _read_registry(self) -> dict:
        """Read registry from blob. Returns empty dict if not found."""
        blob_client = self._get_blob_client()
        try:
            data = blob_client.download_blob().readall()
            return json.loads(data)
        except Exception:
            return {"devices": {}}

    def _write_registry(self, registry: dict) -> None:
        """Write registry to blob (overwrites)."""
        blob_client = self._get_blob_client()
        blob_client.upload_blob(
            json.dumps(registry, indent=2),
            overwrite=True,
        )

    def register(self) -> None:
        """Register this device in the registry."""
        registry = self._read_registry()
        if "devices" not in registry:
            registry["devices"] = {}
        registry["devices"][self._device_id] = {
            "name": platform.node(),
            "platform": platform.system(),
            "registered_at": time.time(),
        }
        self._write_registry(registry)
        logger.info("Registered device: %s", self._device_id)

    def unregister(self) -> None:
        """Remove this device from the registry."""
        registry = self._read_registry()
        if self._device_id in registry.get("devices", {}):
            del registry["devices"][self._device_id]
            self._write_registry(registry)
            logger.info("Unregistered device: %s", self._device_id)

    def get_other_device_ids(self) -> list[str]:
        """Return device IDs of all devices except this one."""
        registry = self._read_registry()
        return [
            did
            for did in registry.get("devices", {})
            if did != self._device_id
        ]

    def get_all_devices(self) -> dict:
        """Return all registered devices (for status display)."""
        registry = self._read_registry()
        return registry.get("devices", {})
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_registry.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add src/copy_sync/registry.py tests/test_registry.py
git commit -m "feat: add DeviceRegistry with Azure Blob-backed device tracking"
```

---

### Task 9: CLI Entry Point (full implementation)

**Files:**
- Modify: `src/copy_sync/__main__.py`
- Create: `tests/test_cli.py`

**Step 1: Write the failing test**

```python
"""Tests for CLI entry point."""

import sys
from unittest.mock import patch, MagicMock

from copy_sync.__main__ import main


class TestCLI:
    def test_no_args_shows_usage(self, capsys):
        with patch("sys.argv", ["copy-sync"]):
            code = main()
        captured = capsys.readouterr()
        assert "Usage" in captured.out or "usage" in captured.out.lower()
        assert code == 0

    def test_init_command(self, tmp_path):
        with patch("sys.argv", ["copy-sync", "init"]), \
             patch("copy_sync.__main__._cmd_init") as mock_init:
            mock_init.return_value = 0
            code = main()
        mock_init.assert_called_once()
        assert code == 0

    def test_start_command(self):
        with patch("sys.argv", ["copy-sync", "start"]), \
             patch("copy_sync.__main__._cmd_start") as mock_start:
            mock_start.return_value = 0
            code = main()
        mock_start.assert_called_once()

    def test_status_command(self):
        with patch("sys.argv", ["copy-sync", "status"]), \
             patch("copy_sync.__main__._cmd_status") as mock_status:
            mock_status.return_value = 0
            code = main()
        mock_status.assert_called_once()

    def test_devices_command(self):
        with patch("sys.argv", ["copy-sync", "devices"]), \
             patch("copy_sync.__main__._cmd_devices") as mock_devices:
            mock_devices.return_value = 0
            code = main()
        mock_devices.assert_called_once()

    def test_unknown_command(self, capsys):
        with patch("sys.argv", ["copy-sync", "foobar"]):
            code = main()
        captured = capsys.readouterr()
        assert code != 0
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_cli.py -v`
Expected: FAIL

**Step 3: Write implementation**

```python
"""CLI entry point for copy-sync."""

from __future__ import annotations

import argparse
import base64
import logging
import signal
import sys
import threading
import time

from copy_sync import __version__
from copy_sync.clipboard.base import ClipboardContent
from copy_sync.config import Config
from copy_sync.models import ClipboardMessage, ContentType
from copy_sync.queue import create_queue_manager


def _cmd_init(args: argparse.Namespace) -> int:
    """Initialize copy-sync configuration."""
    config = Config()
    config.load()

    conn_str = input("Azure Storage connection string: ").strip()
    if not conn_str:
        print("Error: connection string is required.")
        return 1

    config.azure_connection_string = conn_str
    config.save()
    print(f"Config saved to {config.config_file}")
    print(f"Device ID: {config.device_id}")

    # Register device and create queue
    from copy_sync.queue import create_queue_manager
    from copy_sync.registry import DeviceRegistry
    from azure.storage.blob import BlobServiceClient

    qm = create_queue_manager(conn_str, config.device_id)
    qm.ensure_queue(config.device_id)

    blob_svc = BlobServiceClient.from_connection_string(conn_str)
    blob_container = blob_svc.get_container_client("copy-sync-blobs")
    try:
        blob_container.create_container()
    except Exception:
        pass

    registry = DeviceRegistry(blob_container, config.device_id)
    registry.register()
    print("Device registered and queue created.")
    return 0


def _cmd_start(args: argparse.Namespace) -> int:
    """Start clipboard sync daemon."""
    config = Config()
    config.load()

    if not config.azure_connection_string:
        print("Error: run 'copy-sync init' first to configure Azure connection.")
        return 1

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger("copy_sync")

    from copy_sync.clipboard import get_clipboard_backend
    from copy_sync.monitor import ClipboardMonitor
    from copy_sync.writer import ClipboardWriter
    from copy_sync.queue import create_queue_manager
    from copy_sync.registry import DeviceRegistry
    from azure.storage.blob import BlobServiceClient

    backend = get_clipboard_backend()
    qm = create_queue_manager(config.azure_connection_string, config.device_id)
    qm.ensure_queue(config.device_id)

    blob_svc = BlobServiceClient.from_connection_string(config.azure_connection_string)
    blob_container = blob_svc.get_container_client("copy-sync-blobs")
    registry = DeviceRegistry(blob_container, config.device_id)
    registry.register()

    poll_interval = config.poll_interval_ms / 1000.0
    monitor = ClipboardMonitor(backend=backend, poll_interval=poll_interval)
    writer = ClipboardWriter(backend=backend, monitor=monitor)

    def on_clipboard_change(content: ClipboardContent) -> None:
        """Send clipboard content to all other devices."""
        try:
            payload = base64.b64encode(content.data).decode()
            content_type = ContentType(content.content_type)
            msg = ClipboardMessage(
                device_id=config.device_id,
                content_type=content_type,
                payload=payload,
            )
            other_devices = registry.get_other_device_ids()
            for device_id in other_devices:
                qm.send_to_device(device_id, msg)
            if other_devices:
                logger.info(
                    "Sent %s to %d device(s)", content.content_type, len(other_devices)
                )
        except Exception:
            logger.exception("Failed to send clipboard content")

    monitor.on_change(on_clipboard_change)

    # Queue reader loop
    stop_event = threading.Event()

    def queue_reader_loop() -> None:
        """Poll own queue for incoming clipboard content."""
        while not stop_event.is_set():
            try:
                msg = qm.receive(config.device_id)
                if msg is not None:
                    data = base64.b64decode(msg.payload)
                    content = ClipboardContent(
                        content_type=msg.content_type.value, data=data
                    )
                    writer.write(content)
                    logger.info("Received %s from %s", msg.content_type.value, msg.device_id)
            except Exception:
                logger.exception("Error reading queue")
            stop_event.wait(poll_interval)

    def signal_handler(sig, frame):
        print("\nStopping copy-sync...")
        stop_event.set()
        monitor.stop()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    print(f"copy-sync v{__version__} started (device: {config.device_id[:8]}...)")
    print(f"Polling every {config.poll_interval_ms}ms. Press Ctrl+C to stop.")

    monitor.start()
    reader_thread = threading.Thread(target=queue_reader_loop, daemon=True)
    reader_thread.start()

    # Block main thread until stopped
    try:
        while not stop_event.is_set():
            stop_event.wait(1.0)
    except KeyboardInterrupt:
        pass

    monitor.stop()
    stop_event.set()
    reader_thread.join(timeout=5.0)
    print("Stopped.")
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    """Show sync status."""
    config = Config()
    config.load()
    print(f"copy-sync v{__version__}")
    print(f"Device ID: {config.device_id}")
    print(f"Config: {config.config_file}")
    print(f"Azure configured: {'yes' if config.azure_connection_string else 'no'}")
    return 0


def _cmd_devices(args: argparse.Namespace) -> int:
    """List registered devices."""
    config = Config()
    config.load()

    if not config.azure_connection_string:
        print("Error: run 'copy-sync init' first.")
        return 1

    from copy_sync.registry import DeviceRegistry
    from azure.storage.blob import BlobServiceClient

    blob_svc = BlobServiceClient.from_connection_string(config.azure_connection_string)
    blob_container = blob_svc.get_container_client("copy-sync-blobs")
    registry = DeviceRegistry(blob_container, config.device_id)

    devices = registry.get_all_devices()
    if not devices:
        print("No devices registered.")
        return 0

    print(f"Registered devices ({len(devices)}):")
    for did, info in devices.items():
        marker = " (this device)" if did == config.device_id else ""
        name = info.get("name", "unknown")
        plat = info.get("platform", "unknown")
        print(f"  {did[:8]}... — {name} ({plat}){marker}")
    return 0


def _cmd_unregister(args: argparse.Namespace) -> int:
    """Unregister this device."""
    config = Config()
    config.load()

    if not config.azure_connection_string:
        print("Error: run 'copy-sync init' first.")
        return 1

    from copy_sync.registry import DeviceRegistry
    from azure.storage.blob import BlobServiceClient

    blob_svc = BlobServiceClient.from_connection_string(config.azure_connection_string)
    blob_container = blob_svc.get_container_client("copy-sync-blobs")
    registry = DeviceRegistry(blob_container, config.device_id)
    registry.unregister()
    print(f"Device {config.device_id[:8]}... unregistered.")
    return 0


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        prog="copy-sync",
        description=f"copy-sync v{__version__} — Cross-platform clipboard sync via Azure Storage Queue",
    )
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("init", help="Initialize configuration")
    start_parser = subparsers.add_parser("start", help="Start clipboard sync")
    subparsers.add_parser("status", help="Show sync status")
    subparsers.add_parser("devices", help="List registered devices")
    subparsers.add_parser("unregister", help="Unregister this device")

    args = parser.parse_args()

    commands = {
        "init": _cmd_init,
        "start": _cmd_start,
        "status": _cmd_status,
        "devices": _cmd_devices,
        "unregister": _cmd_unregister,
    }

    if args.command is None:
        parser.print_help()
        return 0

    handler = commands.get(args.command)
    if handler is None:
        print(f"Unknown command: {args.command}")
        parser.print_help()
        return 1

    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_cli.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add src/copy_sync/__main__.py tests/test_cli.py
git commit -m "feat: add full CLI with init, start, status, devices, unregister commands"
```

---

### Task 10: GitHub Actions Workflow

**Files:**
- Create: `.github/workflows/build.yml`

**Step 1: Write the workflow**

```yaml
name: Build & Release

on:
  push:
    branches: [main]
    tags: ['v*']
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: pip install -e ".[dev]"

      - name: Run tests
        run: pytest -v

  build:
    needs: test
    if: startsWith(github.ref, 'refs/tags/v')
    strategy:
      fail-fast: false
      matrix:
        include:
          - os: windows-latest
            artifact_name: copy-sync-windows-amd64.exe
            pyinstaller_name: copy-sync
            suffix: .exe
            extra_deps: ".[windows]"
          - os: macos-13
            artifact_name: copy-sync-macos-amd64
            pyinstaller_name: copy-sync
            suffix: ""
            extra_deps: ".[macos]"
          - os: macos-latest
            artifact_name: copy-sync-macos-arm64
            pyinstaller_name: copy-sync
            suffix: ""
            extra_deps: ".[macos]"
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: |
          pip install -e "${{ matrix.extra_deps }}"
          pip install -e ".[build]"

      - name: Build executable
        run: >
          pyinstaller
          --onefile
          --name ${{ matrix.pyinstaller_name }}
          --clean
          src/copy_sync/__main__.py

      - name: Rename artifact
        shell: bash
        run: |
          mv dist/${{ matrix.pyinstaller_name }}${{ matrix.suffix }} dist/${{ matrix.artifact_name }}

      - uses: actions/upload-artifact@v4
        with:
          name: ${{ matrix.artifact_name }}
          path: dist/${{ matrix.artifact_name }}

  release:
    needs: build
    if: startsWith(github.ref, 'refs/tags/v')
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - uses: actions/download-artifact@v4
        with:
          path: artifacts

      - name: List artifacts
        run: find artifacts -type f

      - uses: softprops/action-gh-release@v2
        with:
          generate_release_notes: true
          files: |
            artifacts/**/*
```

**Step 2: Verify YAML syntax**

Run: `python -c "import yaml; yaml.safe_load(open('.github/workflows/build.yml'))"`
Expected: No error

**Step 3: Commit**

```bash
git add .github/workflows/build.yml
git commit -m "ci: add GitHub Actions workflow for test, build, and release"
```

---

### Task 11: PyInstaller Build Script (local)

**Files:**
- Create: `scripts/build.py`

**Step 1: Write the build script**

```python
#!/usr/bin/env python3
"""Local build script for creating copy-sync executables."""

import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
ENTRY_POINT = ROOT / "src" / "copy_sync" / "__main__.py"


def main() -> int:
    system = platform.system().lower()
    machine = platform.machine().lower()

    if system == "darwin":
        arch = "arm64" if machine == "arm64" else "amd64"
        name = f"copy-sync-macos-{arch}"
    elif system == "windows":
        name = "copy-sync-windows-amd64"
    else:
        print(f"Unsupported platform: {system}")
        return 1

    print(f"Building {name}...")
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--clean",
        "--name",
        name,
        str(ENTRY_POINT),
    ]
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode == 0:
        print(f"\nBuild complete: dist/{name}")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
```

**Step 2: Commit**

```bash
git add scripts/build.py
git commit -m "feat: add local PyInstaller build script"
```

---

### Task 12: README

**Files:**
- Create: `README.md`

**Step 1: Write README**

```markdown
# copy-sync

Cross-platform clipboard sync via Azure Storage Queue. Copy on one machine, paste on another.

Supports text, images, files, and rich text (HTML/RTF) across macOS and Windows. No admin permissions required.

## Quick Start

### 1. Download

Grab the latest binary for your platform from [Releases](../../releases):

| Platform | Binary |
|---|---|
| Windows | `copy-sync-windows-amd64.exe` |
| macOS (Intel) | `copy-sync-macos-amd64` |
| macOS (Apple Silicon) | `copy-sync-macos-arm64` |

### 2. Create Azure Storage Account

You need an Azure Storage account. The free tier is more than sufficient.

1. Go to [Azure Portal](https://portal.azure.com)
2. Create a Storage Account
3. Copy the connection string from **Access keys**

### 3. Initialize

```bash
copy-sync init
# Enter your Azure Storage connection string when prompted
```

Run this on **every machine** you want to sync.

### 4. Start Syncing

```bash
copy-sync start
```

That's it. Copy on one machine, it appears on all others within a second.

## Commands

| Command | Description |
|---|---|
| `copy-sync init` | Configure Azure connection (run once per machine) |
| `copy-sync start` | Start clipboard sync |
| `copy-sync status` | Show current configuration |
| `copy-sync devices` | List all registered devices |
| `copy-sync unregister` | Remove this device from sync |

## How It Works

Each device gets its own Azure Storage Queue. When you copy something:

1. The monitor detects the clipboard change
2. Content is serialized and pushed to every other device's queue
3. Each device polls its own queue and writes received content to clipboard

Large content (>64KB, like images) is stored in Azure Blob Storage with a reference in the queue.

## Development

```bash
# Install in dev mode
pip install -e ".[dev]"

# Run tests
pytest -v

# Build executable locally
python scripts/build.py
```

## Cost

Azure Storage Queue pricing: ~$0.0004 per 10,000 operations. For typical clipboard usage, this costs essentially nothing.

## License

MIT
```

**Step 2: Commit**

```bash
git add README.md
git commit -m "docs: add README with setup and usage instructions"
```

---

### Task 13: Final Integration Test

**Step 1: Run full test suite**

Run: `pytest -v`
Expected: All tests pass

**Step 2: Verify CLI runs**

Run: `python -m copy_sync`
Expected: Shows help text

Run: `python -m copy_sync status`
Expected: Shows version and config info

**Step 3: Verify project installs clean**

Run: `pip install -e ".[dev]" && copy-sync status`
Expected: Clean install, status output

**Step 4: Final commit (if any fixups needed)**

```bash
git add -A
git commit -m "chore: final integration fixups"
```

---

### Task 14: Push to GitHub & Tag Release

**Step 1: Create GitHub repository**

Run: `gh repo create copy-sync --public --source=. --push`

**Step 2: Rename branch to main**

Run: `git branch -m master main`
(Do this before push if needed)

**Step 3: Push**

Run: `git push -u origin main`

**Step 4: Tag first release**

Run: `git tag v0.1.0 && git push --tags`

**Step 5: Verify GitHub Actions**

Check: `gh run list` — should see the build workflow running.
Check: `gh release view v0.1.0` — should have binaries after workflow completes.
