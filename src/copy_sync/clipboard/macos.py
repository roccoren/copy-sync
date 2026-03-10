from __future__ import annotations

import pyperclip

from copy_sync.clipboard.base import ClipboardBackend, ClipboardContent


class MacOSClipboard(ClipboardBackend):
    def __init__(self) -> None:
        self._pasteboard = None
        try:
            from AppKit import NSPasteboard
            self._pasteboard = NSPasteboard.generalPasteboard()
        except ImportError:
            pass  # pyobjc not installed — text-only mode

    def read(self) -> ClipboardContent | None:
        if self._pasteboard is not None:
            content = self._read_rich()
            if content is not None:
                return content
        text = pyperclip.paste()
        if text:
            return ClipboardContent(content_type="text", data=text.encode("utf-8"))
        return None

    def _read_rich(self) -> ClipboardContent | None:
        from AppKit import (
            NSPasteboardTypePNG,
            NSPasteboardTypeHTML,
            NSFilenamesPboardType,
        )

        pb = self._pasteboard
        types = pb.types()

        if NSPasteboardTypePNG in types:
            data = pb.dataForType_(NSPasteboardTypePNG)
            if data:
                return ClipboardContent(content_type="image", data=bytes(data))

        if NSPasteboardTypeHTML in types:
            html = pb.stringForType_(NSPasteboardTypeHTML)
            if html:
                return ClipboardContent(content_type="html", data=html.encode("utf-8"))

        if NSFilenamesPboardType in types:
            filenames = pb.propertyListForType_(NSFilenamesPboardType)
            if filenames:
                file_list = "\n".join(filenames)
                return ClipboardContent(content_type="file", data=file_list.encode("utf-8"))

        return None

    def write(self, content: ClipboardContent) -> None:
        if content.content_type == "text":
            pyperclip.copy(content.data.decode("utf-8"))
        elif self._pasteboard is not None:
            self._write_rich(content)
        else:
            if content.content_type in ("html", "file"):
                pyperclip.copy(content.data.decode("utf-8"))

    def _write_rich(self, content: ClipboardContent) -> None:
        from AppKit import (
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
            pb.setString_forType_(content.data.decode("utf-8"), NSPasteboardTypeHTML)
        elif content.content_type == "file":
            filenames = content.data.decode("utf-8").split("\n")
            arr = NSArray.arrayWithArray_(filenames)
            pb.setPropertyList_forType_(arr, NSFilenamesPboardType)
