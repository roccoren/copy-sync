#!/usr/bin/env python3
"""Local build script for creating copy-sync executables."""

import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
ENTRY_POINT = ROOT / "src" / "copy_sync" / "__main__.py"


def main() -> int:
    system = platform.system().lower()
    machine = platform.machine().lower()

    if system == "darwin":
        arch = "arm64" if machine == "arm64" else "amd64"
        name = f"copy-sync-macos-{arch}"
    elif system == "windows":
        name = "copy-sync-windows-amd64"
    else:
        print(f"Unsupported platform: {system}")
        return 1

    print(f"Building {name}...")
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--clean",
        "--name",
        name,
        str(ENTRY_POINT),
    ]
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode == 0:
        print(f"\nBuild complete: dist/{name}")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
