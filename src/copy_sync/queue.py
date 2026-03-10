from __future__ import annotations

import json
import logging
import uuid

from azure.storage.blob import BlobServiceClient, ContainerClient
from azure.storage.queue import QueueServiceClient

from copy_sync.models import ClipboardMessage

logger = logging.getLogger(__name__)

BLOB_CONTAINER_NAME = "copy-sync-blobs"


class QueueManager:
    def __init__(
        self,
        queue_service_client: QueueServiceClient,
        blob_container_client: ContainerClient,
        device_id: str,
        max_queue_payload_bytes: int = 64 * 1024,
    ) -> None:
        self._queue_svc = queue_service_client
        self._blob_container = blob_container_client
        self._device_id = device_id
        self._max_payload = max_queue_payload_bytes

    @staticmethod
    def queue_name_for(device_id: str) -> str:
        return f"queue-{device_id}"

    def ensure_queue(self, device_id: str) -> None:
        queue_name = self.queue_name_for(device_id)
        queue_client = self._queue_svc.get_queue_client(queue_name)
        try:
            queue_client.create_queue()
            logger.info("Created queue: %s", queue_name)
        except Exception:
            pass  # Queue already exists

    def send_to_device(self, target_device_id: str, message: ClipboardMessage) -> None:
        serialized = json.dumps(message.to_dict())

        if len(serialized.encode()) > self._max_payload:
            blob_name = f"{self._device_id}/{uuid.uuid4().hex}"
            blob_client = self._blob_container.get_blob_client(blob_name)
            blob_client.upload_blob(message.payload.encode(), overwrite=True)
            message = ClipboardMessage(
                device_id=message.device_id,
                content_type=message.content_type,
                payload=blob_client.url,
                is_blob=True,
                timestamp=message.timestamp,
            )
            serialized = json.dumps(message.to_dict())
            logger.info("Uploaded large payload to blob: %s", blob_name)

        queue_name = self.queue_name_for(target_device_id)
        queue_client = self._queue_svc.get_queue_client(queue_name)
        queue_client.send_message(serialized)
        logger.debug("Sent message to %s", queue_name)

    def receive(self, device_id: str) -> ClipboardMessage | None:
        queue_name = self.queue_name_for(device_id)
        queue_client = self._queue_svc.get_queue_client(queue_name)
        messages = queue_client.receive_messages(messages_per_page=1, max_messages=1)

        msg_list = list(messages)
        if not msg_list:
            return None

        raw_msg = msg_list[0]
        data = json.loads(raw_msg.content)
        message = ClipboardMessage.from_dict(data)

        if message.is_blob:
            blob_name = message.payload
            if "/" in blob_name and "blob.core" in blob_name:
                parts = blob_name.split(BLOB_CONTAINER_NAME + "/")
                blob_name = parts[-1] if len(parts) > 1 else blob_name
            blob_client = self._blob_container.get_blob_client(blob_name)
            payload_bytes = blob_client.download_blob().readall()
            message = ClipboardMessage(
                device_id=message.device_id,
                content_type=message.content_type,
                payload=payload_bytes.decode(),
                is_blob=False,
                timestamp=message.timestamp,
            )
            logger.info("Downloaded blob payload: %s", blob_name)

        queue_client.delete_message(raw_msg)
        logger.debug("Processed and deleted message from %s", queue_name)
        return message


def create_queue_manager(
    connection_string: str,
    device_id: str,
) -> QueueManager:
    queue_svc = QueueServiceClient.from_connection_string(connection_string)
    blob_svc = BlobServiceClient.from_connection_string(connection_string)
    blob_container = blob_svc.get_container_client(BLOB_CONTAINER_NAME)
    try:
        blob_container.create_container()
    except Exception:
        pass  # already exists
    return QueueManager(
        queue_service_client=queue_svc,
        blob_container_client=blob_container,
        device_id=device_id,
    )
