"""Tests for CLI entry point."""

import sys
from unittest.mock import patch, MagicMock

from copy_sync.__main__ import main


class TestCLI:
    def test_no_args_shows_usage(self, capsys):
        with patch("sys.argv", ["copy-sync"]):
            code = main()
        captured = capsys.readouterr()
        assert "Usage" in captured.out or "usage" in captured.out.lower()
        assert code == 0

    def test_init_command(self, tmp_path):
        with patch("sys.argv", ["copy-sync", "init"]), \
             patch("copy_sync.__main__._cmd_init") as mock_init:
            mock_init.return_value = 0
            code = main()
        mock_init.assert_called_once()
        assert code == 0

    def test_start_command(self):
        with patch("sys.argv", ["copy-sync", "start"]), \
             patch("copy_sync.__main__._cmd_start") as mock_start:
            mock_start.return_value = 0
            code = main()
        mock_start.assert_called_once()

    def test_status_command(self):
        with patch("sys.argv", ["copy-sync", "status"]), \
             patch("copy_sync.__main__._cmd_status") as mock_status:
            mock_status.return_value = 0
            code = main()
        mock_status.assert_called_once()

    def test_devices_command(self):
        with patch("sys.argv", ["copy-sync", "devices"]), \
             patch("copy_sync.__main__._cmd_devices") as mock_devices:
            mock_devices.return_value = 0
            code = main()
        mock_devices.assert_called_once()

    def test_unknown_command(self, capsys):
        import pytest
        with patch("sys.argv", ["copy-sync", "foobar"]):
            with pytest.raises(SystemExit) as exc_info:
                main()
        assert exc_info.value.code != 0
