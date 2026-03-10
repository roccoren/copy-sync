from __future__ import annotations

import platform

from copy_sync.clipboard.base import ClipboardBackend, ClipboardContent


def get_clipboard_backend() -> ClipboardBackend:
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
