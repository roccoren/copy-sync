"""Device registry — tracks devices via shared Azure Blob."""

from __future__ import annotations

import json
import logging
import platform
import time

from azure.storage.blob import ContainerClient

logger = logging.getLogger(__name__)

REGISTRY_BLOB_NAME = "device-registry.json"


class DeviceRegistry:
    """Manages device registration via a shared JSON blob in Azure."""

    def __init__(
        self,
        blob_container_client: ContainerClient,
        device_id: str,
    ) -> None:
        self._blob_container = blob_container_client
        self._device_id = device_id

    def _get_blob_client(self):
        return self._blob_container.get_blob_client(REGISTRY_BLOB_NAME)

    def _read_registry(self) -> dict:
        """Read registry from blob. Returns empty dict if not found."""
        blob_client = self._get_blob_client()
        try:
            data = blob_client.download_blob().readall()
            return json.loads(data)
        except Exception:
            return {"devices": {}}

    def _write_registry(self, registry: dict) -> None:
        """Write registry to blob (overwrites)."""
        blob_client = self._get_blob_client()
        blob_client.upload_blob(
            json.dumps(registry, indent=2),
            overwrite=True,
        )

    def register(self) -> None:
        """Register this device in the registry."""
        registry = self._read_registry()
        if "devices" not in registry:
            registry["devices"] = {}
        registry["devices"][self._device_id] = {
            "name": platform.node(),
            "platform": platform.system(),
            "registered_at": time.time(),
        }
        self._write_registry(registry)
        logger.info("Registered device: %s", self._device_id)

    def unregister(self) -> None:
        """Remove this device from the registry."""
        registry = self._read_registry()
        if self._device_id in registry.get("devices", {}):
            del registry["devices"][self._device_id]
            self._write_registry(registry)
            logger.info("Unregistered device: %s", self._device_id)

    def get_other_device_ids(self) -> list[str]:
        """Return device IDs of all devices except this one."""
        registry = self._read_registry()
        return [
            did
            for did in registry.get("devices", {})
            if did != self._device_id
        ]

    def get_all_devices(self) -> dict:
        """Return all registered devices (for status display)."""
        registry = self._read_registry()
        return registry.get("devices", {})
