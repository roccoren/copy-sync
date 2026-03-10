"""CLI entry point for copy-sync."""

from __future__ import annotations

import argparse
import base64
import logging
import signal
import sys
import threading
import time

from copy_sync import __version__
from copy_sync.clipboard.base import ClipboardContent
from copy_sync.config import Config
from copy_sync.models import ClipboardMessage, ContentType
from copy_sync.queue import create_queue_manager


def _cmd_init(args: argparse.Namespace) -> int:
    """Initialize copy-sync configuration."""
    config = Config()
    config.load()

    conn_str = input("Azure Storage connection string: ").strip()
    if not conn_str:
        print("Error: connection string is required.")
        return 1

    config.azure_connection_string = conn_str
    config.save()
    print(f"Config saved to {config.config_file}")
    print(f"Device ID: {config.device_id}")

    # Register device and create queue
    from copy_sync.queue import create_queue_manager
    from copy_sync.registry import DeviceRegistry
    from azure.storage.blob import BlobServiceClient

    qm = create_queue_manager(conn_str, config.device_id)
    qm.ensure_queue(config.device_id)

    blob_svc = BlobServiceClient.from_connection_string(conn_str)
    blob_container = blob_svc.get_container_client("copy-sync-blobs")
    try:
        blob_container.create_container()
    except Exception:
        pass

    registry = DeviceRegistry(blob_container, config.device_id)
    registry.register()
    print("Device registered and queue created.")
    return 0


def _cmd_start(args: argparse.Namespace) -> int:
    """Start clipboard sync daemon."""
    config = Config()
    config.load()

    if not config.azure_connection_string:
        print("Error: run 'copy-sync init' first to configure Azure connection.")
        return 1

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger("copy_sync")

    from copy_sync.clipboard import get_clipboard_backend
    from copy_sync.monitor import ClipboardMonitor
    from copy_sync.writer import ClipboardWriter
    from copy_sync.queue import create_queue_manager
    from copy_sync.registry import DeviceRegistry
    from azure.storage.blob import BlobServiceClient

    backend = get_clipboard_backend()
    qm = create_queue_manager(config.azure_connection_string, config.device_id)
    qm.ensure_queue(config.device_id)

    blob_svc = BlobServiceClient.from_connection_string(config.azure_connection_string)
    blob_container = blob_svc.get_container_client("copy-sync-blobs")
    registry = DeviceRegistry(blob_container, config.device_id)
    registry.register()

    poll_interval = config.poll_interval_ms / 1000.0
    monitor = ClipboardMonitor(backend=backend, poll_interval=poll_interval)
    writer = ClipboardWriter(backend=backend, monitor=monitor)

    def on_clipboard_change(content: ClipboardContent) -> None:
        """Send clipboard content to all other devices."""
        try:
            payload = base64.b64encode(content.data).decode()
            content_type = ContentType(content.content_type)
            msg = ClipboardMessage(
                device_id=config.device_id,
                content_type=content_type,
                payload=payload,
            )
            other_devices = registry.get_other_device_ids()
            for device_id in other_devices:
                qm.send_to_device(device_id, msg)
            if other_devices:
                logger.info(
                    "Sent %s to %d device(s)", content.content_type, len(other_devices)
                )
        except Exception:
            logger.exception("Failed to send clipboard content")

    monitor.on_change(on_clipboard_change)

    # Queue reader loop
    stop_event = threading.Event()

    def queue_reader_loop() -> None:
        """Poll own queue for incoming clipboard content."""
        while not stop_event.is_set():
            try:
                msg = qm.receive(config.device_id)
                if msg is not None:
                    data = base64.b64decode(msg.payload)
                    content = ClipboardContent(
                        content_type=msg.content_type.value, data=data
                    )
                    writer.write(content)
                    logger.info("Received %s from %s", msg.content_type.value, msg.device_id)
            except Exception:
                logger.exception("Error reading queue")
            stop_event.wait(poll_interval)

    def signal_handler(sig, frame):
        print("\nStopping copy-sync...")
        stop_event.set()
        monitor.stop()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    print(f"copy-sync v{__version__} started (device: {config.device_id[:8]}...)")
    print(f"Polling every {config.poll_interval_ms}ms. Press Ctrl+C to stop.")

    monitor.start()
    reader_thread = threading.Thread(target=queue_reader_loop, daemon=True)
    reader_thread.start()

    # Block main thread until stopped
    try:
        while not stop_event.is_set():
            stop_event.wait(1.0)
    except KeyboardInterrupt:
        pass

    monitor.stop()
    stop_event.set()
    reader_thread.join(timeout=5.0)
    print("Stopped.")
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    """Show sync status."""
    config = Config()
    config.load()
    print(f"copy-sync v{__version__}")
    print(f"Device ID: {config.device_id}")
    print(f"Config: {config.config_file}")
    print(f"Azure configured: {'yes' if config.azure_connection_string else 'no'}")
    return 0


def _cmd_devices(args: argparse.Namespace) -> int:
    """List registered devices."""
    config = Config()
    config.load()

    if not config.azure_connection_string:
        print("Error: run 'copy-sync init' first.")
        return 1

    from copy_sync.registry import DeviceRegistry
    from azure.storage.blob import BlobServiceClient

    blob_svc = BlobServiceClient.from_connection_string(config.azure_connection_string)
    blob_container = blob_svc.get_container_client("copy-sync-blobs")
    registry = DeviceRegistry(blob_container, config.device_id)

    devices = registry.get_all_devices()
    if not devices:
        print("No devices registered.")
        return 0

    print(f"Registered devices ({len(devices)}):")
    for did, info in devices.items():
        marker = " (this device)" if did == config.device_id else ""
        name = info.get("name", "unknown")
        plat = info.get("platform", "unknown")
        print(f"  {did[:8]}... — {name} ({plat}){marker}")
    return 0


def _cmd_unregister(args: argparse.Namespace) -> int:
    """Unregister this device."""
    config = Config()
    config.load()

    if not config.azure_connection_string:
        print("Error: run 'copy-sync init' first.")
        return 1

    from copy_sync.registry import DeviceRegistry
    from azure.storage.blob import BlobServiceClient

    blob_svc = BlobServiceClient.from_connection_string(config.azure_connection_string)
    blob_container = blob_svc.get_container_client("copy-sync-blobs")
    registry = DeviceRegistry(blob_container, config.device_id)
    registry.unregister()
    print(f"Device {config.device_id[:8]}... unregistered.")
    return 0


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        prog="copy-sync",
        description=f"copy-sync v{__version__} — Cross-platform clipboard sync via Azure Storage Queue",
    )
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("init", help="Initialize configuration")
    start_parser = subparsers.add_parser("start", help="Start clipboard sync")
    subparsers.add_parser("status", help="Show sync status")
    subparsers.add_parser("devices", help="List registered devices")
    subparsers.add_parser("unregister", help="Unregister this device")

    args = parser.parse_args()

    commands = {
        "init": _cmd_init,
        "start": _cmd_start,
        "status": _cmd_status,
        "devices": _cmd_devices,
        "unregister": _cmd_unregister,
    }

    if args.command is None:
        parser.print_help()
        return 0

    handler = commands.get(args.command)
    if handler is None:
        print(f"Unknown command: {args.command}")
        parser.print_help()
        return 1

    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
