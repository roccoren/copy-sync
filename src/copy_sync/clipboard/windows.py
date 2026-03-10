from __future__ import annotations

import pyperclip

from copy_sync.clipboard.base import ClipboardBackend, ClipboardContent


class WindowsClipboard(ClipboardBackend):
    def __init__(self) -> None:
        self._has_win32 = False
        try:
            import win32clipboard  # noqa: F401
            self._has_win32 = True
        except ImportError:
            pass  # pywin32 not installed — text-only mode

    def read(self) -> ClipboardContent | None:
        if self._has_win32:
            content = self._read_rich()
            if content is not None:
                return content
        text = pyperclip.paste()
        if text:
            return ClipboardContent(content_type="text", data=text.encode("utf-8"))
        return None

    def _read_rich(self) -> ClipboardContent | None:
        import win32clipboard
        import win32con

        try:
            win32clipboard.OpenClipboard()

            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_DIB):
                data = win32clipboard.GetClipboardData(win32con.CF_DIB)
                if data:
                    return ClipboardContent(content_type="image", data=bytes(data))

            cf_html = win32clipboard.RegisterClipboardFormat("HTML Format")
            if win32clipboard.IsClipboardFormatAvailable(cf_html):
                data = win32clipboard.GetClipboardData(cf_html)
                if data:
                    return ClipboardContent(
                        content_type="html",
                        data=data if isinstance(data, bytes) else data.encode("utf-8"),
                    )

            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_HDROP):
                data = win32clipboard.GetClipboardData(win32con.CF_HDROP)
                if data:
                    file_list = "\n".join(data)
                    return ClipboardContent(content_type="file", data=file_list.encode("utf-8"))

        except Exception:
            pass
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass

        return None

    def write(self, content: ClipboardContent) -> None:
        if content.content_type == "text":
            pyperclip.copy(content.data.decode("utf-8"))
        elif self._has_win32:
            self._write_rich(content)
        else:
            if content.content_type in ("html", "file"):
                pyperclip.copy(content.data.decode("utf-8"))

    def _write_rich(self, content: ClipboardContent) -> None:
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
                pyperclip.copy(content.data.decode("utf-8"))

        except Exception:
            pass
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass
