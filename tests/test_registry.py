"""Tests for DeviceRegistry."""

import json
from unittest.mock import MagicMock

from copy_sync.registry import DeviceRegistry


class TestDeviceRegistry:
    def _make_registry(self) -> tuple[DeviceRegistry, MagicMock]:
        blob_container = MagicMock()
        registry = DeviceRegistry(
            blob_container_client=blob_container,
            device_id="device-a",
        )
        return registry, blob_container

    def test_register_new_device(self):
        registry, blob_container = self._make_registry()
        blob_client = MagicMock()
        blob_container.get_blob_client.return_value = blob_client
        # No existing registry
        blob_client.download_blob.side_effect = Exception("NotFound")

        registry.register()

        blob_client.upload_blob.assert_called_once()
        uploaded = json.loads(blob_client.upload_blob.call_args[0][0])
        assert "device-a" in uploaded["devices"]

    def test_register_existing_device_idempotent(self):
        registry, blob_container = self._make_registry()
        blob_client = MagicMock()
        blob_container.get_blob_client.return_value = blob_client

        existing = json.dumps({"devices": {"device-a": {"name": "old"}}})
        download = MagicMock()
        download.readall.return_value = existing.encode()
        blob_client.download_blob.return_value = download

        registry.register()

        blob_client.upload_blob.assert_called_once()

    def test_register_adds_to_existing_devices(self):
        registry, blob_container = self._make_registry()
        blob_client = MagicMock()
        blob_container.get_blob_client.return_value = blob_client

        existing = json.dumps({"devices": {"device-b": {"name": "other"}}})
        download = MagicMock()
        download.readall.return_value = existing.encode()
        blob_client.download_blob.return_value = download

        registry.register()

        uploaded = json.loads(blob_client.upload_blob.call_args[0][0])
        assert "device-a" in uploaded["devices"]
        assert "device-b" in uploaded["devices"]

    def test_get_other_device_ids(self):
        registry, blob_container = self._make_registry()
        blob_client = MagicMock()
        blob_container.get_blob_client.return_value = blob_client

        existing = json.dumps({
            "devices": {
                "device-a": {},
                "device-b": {},
                "device-c": {},
            }
        })
        download = MagicMock()
        download.readall.return_value = existing.encode()
        blob_client.download_blob.return_value = download

        others = registry.get_other_device_ids()
        assert set(others) == {"device-b", "device-c"}

    def test_get_other_device_ids_empty_registry(self):
        registry, blob_container = self._make_registry()
        blob_client = MagicMock()
        blob_container.get_blob_client.return_value = blob_client
        blob_client.download_blob.side_effect = Exception("NotFound")

        others = registry.get_other_device_ids()
        assert others == []

    def test_unregister(self):
        registry, blob_container = self._make_registry()
        blob_client = MagicMock()
        blob_container.get_blob_client.return_value = blob_client

        existing = json.dumps({
            "devices": {
                "device-a": {},
                "device-b": {},
            }
        })
        download = MagicMock()
        download.readall.return_value = existing.encode()
        blob_client.download_blob.return_value = download

        registry.unregister()

        uploaded = json.loads(blob_client.upload_blob.call_args[0][0])
        assert "device-a" not in uploaded["devices"]
        assert "device-b" in uploaded["devices"]
