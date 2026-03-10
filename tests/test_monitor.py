import threading
import time
from unittest.mock import MagicMock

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
        assert len(changes) == 1

    def test_suppression_skips_one_change(self):
        backend = MagicMock()
        contents = [
            self._make_content("original"),
            self._make_content("from_sync"),
            self._make_content("from_sync"),
            self._make_content("user_copy"),
        ]
        backend.read.side_effect = contents + [self._make_content("user_copy")] * 100

        changes = []
        monitor = ClipboardMonitor(backend=backend, poll_interval=0.01)
        monitor.on_change(lambda c: changes.append(c))
        monitor.start()
        time.sleep(0.05)
        monitor.suppress_next()
        time.sleep(0.15)
        monitor.stop()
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
        assert backend.read.call_count == count_after_stop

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
