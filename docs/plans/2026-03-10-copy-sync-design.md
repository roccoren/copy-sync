# copy-sync — Cross-Platform Clipboard Sync via Azure Storage Queue

**Date**: 2026-03-10  
**Status**: Approved

## Overview

A Python CLI tool that syncs clipboard content (text, images, files, rich text) across 3+ machines (macOS and Windows) via Azure Storage Queue. No admin permissions required. Packaged as a standalone executable via PyInstaller. Automated builds via GitHub Actions produce platform binaries on every release.

## Requirements

| Requirement | Decision |
|---|---|
| Language | Python 3.11+, packaged as executable (PyInstaller) |
| Content types | All clipboard content (text, images, files, rich text) |
| Azure service | Azure Storage Queue (+ Blob for content >64KB) |
| Encryption | None |
| Machines | 3+ (fan-out via per-device queues) |
| Admin rights | Not required |
| Platforms | macOS + Windows |
| CI/CD | GitHub Actions — auto-build binaries on push/tag |

## Architecture

```
Device A (macOS)              Azure Storage                Device B (Windows)
┌──────────────────┐    ┌───────────────────────┐    ┌──────────────────┐
│  ClipboardMonitor│    │  queue-device-b        │    │  ClipboardMonitor│
│  (poll 500ms)    │───>│  queue-device-c        │    │  (poll 500ms)    │
│                  │    │  queue-device-...       │    │                  │
│  QueueReader     │    │                        │    │  QueueReader     │
│  (queue-device-a)│<───│  blob-container        │───>│  (queue-device-b)│
└──────────────────┘    │  (images/files >64KB)  │    └──────────────────┘
                        └───────────────────────┘
```

**Fan-out model**: When Device A copies, it pushes a message to the queue of every *other* registered device. Each device reads only from its own queue.

## Components

### 1. ClipboardMonitor

Polls clipboard every 500ms, detects changes via content hashing.

- **Text**: via `pyperclip` (cross-platform)
- **Images**: platform-native — `win32clipboard` (Windows), `AppKit.NSPasteboard` (macOS)
- **Files**: detect file references on clipboard (file paths)
- **Rich text (HTML/RTF)**: platform-native pasteboard access

### 2. ClipboardWriter

Writes incoming synced content to local clipboard. Sets a suppression flag so the monitor ignores the write (prevents echo loops).

### 3. QueueManager

Azure Storage Queue + Blob operations:

- **On copy**: serialize content → push to all other devices' queues
- **On poll**: read own queue → deserialize → write to clipboard
- **Large content (>64KB)**: upload to Blob Storage, send blob reference in queue message

### 4. DeviceRegistry

Tracks registered devices via a shared Azure Blob (JSON):

- Each device auto-generates a UUID `device_id`, persisted locally
- Registry is a JSON blob listing all device IDs + metadata
- On startup, device reads registry to discover other devices' queues
- Auto-creates its own queue if missing

### 5. Config

YAML config in user home directory (`~/.copy-sync/config.yaml`):

```yaml
device_id: "auto-generated-uuid"
azure_connection_string: "DefaultEndpointsProtocol=https;..."
poll_interval_ms: 500
max_content_size_kb: 10240  # 10MB max
content_types:
  - text
  - image
  - file
  - html
```

## Data Flow

### Copy (outbound)

1. Monitor detects clipboard change (hash comparison)
2. Serialize: `{ device_id, content_type, payload_or_blob_ref, timestamp }`
3. If payload > 64KB → upload to blob → use blob URL as payload
4. Push message to every other device's queue

### Receive (inbound)

1. QueueReader polls own queue (every 500ms)
2. Receives message → verify `device_id != self` (safety check)
3. If blob reference → download from blob
4. Deserialize → ClipboardWriter writes to local clipboard
5. Set echo-suppression flag
6. Delete message from queue

## Message Format

```json
{
  "v": 1,
  "device_id": "uuid-of-sender",
  "content_type": "text|image|file|html",
  "payload": "base64-encoded-content-or-blob-url",
  "is_blob": false,
  "timestamp": 1710000000.123
}
```

## Echo Loop Prevention

When a device receives synced content and writes it to clipboard, the monitor would detect it as a "new" change and re-sync it back.

**Solution**: `ClipboardWriter` sets a thread-local flag `_suppress_next = True`. `ClipboardMonitor` checks this flag before dispatching — if set, skip and clear.

## Project Structure

```
copy-sync/
├── pyproject.toml              # Project metadata, dependencies, PyInstaller config
├── src/
│   └── copy_sync/
│       ├── __init__.py
│       ├── __main__.py          # CLI entry point
│       ├── monitor.py           # ClipboardMonitor (polling + change detection)
│       ├── writer.py            # ClipboardWriter (write + echo suppression)
│       ├── queue.py             # QueueManager (Azure Storage Queue + Blob)
│       ├── registry.py          # DeviceRegistry (device tracking via Azure Blob)
│       ├── clipboard/
│       │   ├── __init__.py      # Platform detection + factory
│       │   ├── base.py          # Abstract clipboard interface
│       │   ├── macos.py         # macOS NSPasteboard (images, files, rich text)
│       │   └── windows.py       # Win32 clipboard (images, files, rich text)
│       ├── config.py            # Config loader (~/.copy-sync/config.yaml)
│       └── models.py            # Message dataclasses
├── tests/
│   ├── test_monitor.py
│   ├── test_queue.py
│   ├── test_writer.py
│   └── test_registry.py
├── .github/
│   └── workflows/
│       └── build.yml            # GitHub Actions: build + release binaries
├── scripts/
│   └── build.py                 # Local PyInstaller build script
└── README.md
```

## Dependencies

| Package | Purpose | Platform |
|---|---|---|
| `pyperclip` | Cross-platform text clipboard | All |
| `azure-storage-queue` | Azure Storage Queue SDK | All |
| `azure-storage-blob` | Azure Blob Storage (large content) | All |
| `pyyaml` | Config file parsing | All |
| `pyobjc-framework-Cocoa` | macOS NSPasteboard (images/files) | macOS only |
| `pywin32` | Win32 clipboard API (images/files) | Windows only |
| `pyinstaller` | Executable packaging | Dev only |

## GitHub Actions CI/CD

### Trigger

- **On tag push** (`v*`): Build release binaries for both platforms
- **On push to main**: Run tests only

### Build Matrix

| Platform | Runner | Output |
|---|---|---|
| Windows | `windows-latest` | `copy-sync-windows-amd64.exe` |
| macOS (Intel) | `macos-13` | `copy-sync-macos-amd64` |
| macOS (Apple Silicon) | `macos-latest` | `copy-sync-macos-arm64` |

### Workflow

```yaml
name: Build & Release

on:
  push:
    tags: ['v*']
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - run: pip install -e ".[dev]"
      - run: pytest

  build:
    needs: test
    strategy:
      matrix:
        include:
          - os: windows-latest
            artifact: copy-sync-windows-amd64.exe
          - os: macos-13
            artifact: copy-sync-macos-amd64
          - os: macos-latest
            artifact: copy-sync-macos-arm64
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - run: pip install -e ".[build]"
      - run: pyinstaller --onefile --name ${{ matrix.artifact }} src/copy_sync/__main__.py
      - uses: actions/upload-artifact@v4
        with:
          name: ${{ matrix.artifact }}
          path: dist/${{ matrix.artifact }}

  release:
    needs: build
    if: startsWith(github.ref, 'refs/tags/v')
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - uses: actions/download-artifact@v4
      - uses: softprops/action-gh-release@v2
        with:
          files: |
            **/*.exe
            **/copy-sync-macos-*
```

### Release Flow

1. Develop on `main` branch
2. Tag a version: `git tag v0.1.0 && git push --tags`
3. GitHub Actions: runs tests → builds binaries on all 3 platforms → creates GitHub Release with attached binaries
4. Users download the binary for their platform from the Releases page

## CLI Interface

```bash
# First run — interactive setup
copy-sync init
# Prompts for Azure connection string, saves config

# Start syncing (foreground)
copy-sync start

# Start syncing (background/daemon)
copy-sync start --daemon

# Show status
copy-sync status

# List registered devices
copy-sync devices

# Remove this device from registry
copy-sync unregister
```

## Open Questions (deferred)

- **Conflict resolution**: If two devices copy simultaneously, last-write-wins (by timestamp). Acceptable for v1.
- **Rate limiting**: No throttling in v1. If a user copies rapidly, all events sync. Could add debouncing later.
- **Offline support**: Messages stay in queue (7-day retention). Device syncs when back online.
