import base64
import json
from unittest.mock import MagicMock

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

        large_payload = base64.b64encode(b"x" * 100_000).decode()
        msg = ClipboardMessage(
            device_id="device-a",
            content_type=ContentType.IMAGE,
            payload=large_payload,
            timestamp=1710000000.0,
        )
        manager.send_to_device("device-b", msg)

        blob_svc.get_blob_client.assert_called_once()
        blob_client.upload_blob.assert_called_once()

        sent = json.loads(queue_client.send_message.call_args[0][0])
        assert sent["is_blob"] is True
        assert "blob.storage" in sent["payload"]

    def test_receive_message(self):
        manager, queue_svc, blob_svc = self._make_manager()
        queue_client = MagicMock()
        queue_svc.get_queue_client.return_value = queue_client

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
        assert result.is_blob is False
        blob_svc.get_blob_client.assert_called_once_with("blob-ref-123")

    def test_ensure_queue_exists(self):
        manager, queue_svc, blob_svc = self._make_manager()
        queue_client = MagicMock()
        queue_svc.get_queue_client.return_value = queue_client
        manager.ensure_queue("device-a")
        queue_client.create_queue.assert_called_once()

    def test_queue_name_format(self):
        assert QueueManager.queue_name_for("my-device-123") == "queue-my-device-123"
