# copy-sync

Cross-platform clipboard sync via Azure Storage Queue. Copy on one machine, paste on another.

Supports text, images, files, and rich text (HTML/RTF) across macOS and Windows. No admin permissions required.

## Quick Start

### 1. Download

Grab the latest binary for your platform from [Releases](../../releases):

| Platform | Binary |
|---|---|
| Windows | `copy-sync-windows-amd64.exe` |
| macOS (Intel) | `copy-sync-macos-amd64` |
| macOS (Apple Silicon) | `copy-sync-macos-arm64` |

### 2. Create Azure Storage Account

You need an Azure Storage account. The free tier is more than sufficient.

1. Go to [Azure Portal](https://portal.azure.com)
2. Create a Storage Account
3. Copy the connection string from **Access keys**

### 3. Initialize

```bash
copy-sync init
# Enter your Azure Storage connection string when prompted
```

Run this on **every machine** you want to sync.

### 4. Start Syncing

```bash
copy-sync start
```

That's it. Copy on one machine, it appears on all others within a second.

## Commands

| Command | Description |
|---|---|
| `copy-sync init` | Configure Azure connection (run once per machine) |
| `copy-sync start` | Start clipboard sync |
| `copy-sync status` | Show current configuration |
| `copy-sync devices` | List all registered devices |
| `copy-sync unregister` | Remove this device from sync |

## How It Works

Each device gets its own Azure Storage Queue. When you copy something:

1. The monitor detects the clipboard change
2. Content is serialized and pushed to every other device's queue
3. Each device polls its own queue and writes received content to clipboard

Large content (>64KB, like images) is stored in Azure Blob Storage with a reference in the queue.

## Development

```bash
# Install in dev mode
pip install -e ".[dev]"

# Run tests
pytest -v

# Build executable locally
python scripts/build.py
```

## Cost

Azure Storage Queue pricing: ~$0.0004 per 10,000 operations. For typical clipboard usage, this costs essentially nothing.

## License

MIT
