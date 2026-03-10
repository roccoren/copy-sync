"""CLI entry point for copy-sync."""

import sys


def main() -> int:
    print(f"copy-sync v0.1.0")
    print("Usage: copy-sync [init|start|status|devices|unregister]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
