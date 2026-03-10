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
        call_order = []
        backend = MagicMock()
        backend.write.side_effect = lambda c: call_order.append("write")
        monitor = MagicMock(spec=ClipboardMonitor)
        monitor.suppress_next.side_effect = lambda: call_order.append("suppress")
        writer = ClipboardWriter(backend=backend, monitor=monitor)
        content = ClipboardContent(content_type="text", data=b"hello")
        writer.write(content)
        assert call_order == ["suppress", "write"]
