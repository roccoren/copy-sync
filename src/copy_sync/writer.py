from __future__ import annotations

import logging

from copy_sync.clipboard.base import ClipboardBackend, ClipboardContent
from copy_sync.monitor import ClipboardMonitor

logger = logging.getLogger(__name__)


class ClipboardWriter:
    def __init__(
        self,
        backend: ClipboardBackend,
        monitor: ClipboardMonitor,
    ) -> None:
        self._backend = backend
        self._monitor = monitor

    def write(self, content: ClipboardContent) -> None:
        self._monitor.suppress_next()
        self._backend.write(content)
        logger.info(
            "Wrote %s content to clipboard (%d bytes)",
            content.content_type,
            len(content.data),
        )
