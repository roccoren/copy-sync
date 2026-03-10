from __future__ import annotations

import logging
import threading
from typing import Callable

from copy_sync.clipboard.base import ClipboardBackend, ClipboardContent

logger = logging.getLogger(__name__)


class ClipboardMonitor:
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
        self._callbacks.append(callback)

    def suppress_next(self) -> None:
        self._suppress.set()

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _poll_loop(self) -> None:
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
        for callback in self._callbacks:
            try:
                callback(content)
            except Exception:
                logger.exception("Error in clipboard change callback")
