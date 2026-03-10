import platform
from unittest.mock import patch

import pytest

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
        with pytest.raises(TypeError):
            ClipboardBackend()

    def test_subclass_must_implement_read(self):
        class Incomplete(ClipboardBackend):
            def write(self, content: ClipboardContent) -> None:
                pass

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
        from copy_sync.clipboard import get_clipboard_backend
        with pytest.raises(NotImplementedError, match="Linux"):
            get_clipboard_backend()
