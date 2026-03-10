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
