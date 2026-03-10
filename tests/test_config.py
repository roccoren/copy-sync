import os
from pathlib import Path
from unittest.mock import patch

import yaml

from copy_sync.config import Config, DEFAULT_CONFIG_DIR


class TestConfig:
    def test_default_values(self, tmp_path):
        config = Config(config_dir=tmp_path)
        assert config.poll_interval_ms == 500
        assert config.max_content_size_kb == 10240
        assert config.content_types == ["text", "image", "file", "html"]
        assert config.azure_connection_string == ""

    def test_device_id_auto_generated(self, tmp_path):
        config = Config(config_dir=tmp_path)
        assert config.device_id != ""
        assert len(config.device_id) == 36  # UUID format

    def test_device_id_persisted(self, tmp_path):
        config1 = Config(config_dir=tmp_path)
        config1.save()
        config2 = Config(config_dir=tmp_path)
        config2.load()
        assert config1.device_id == config2.device_id

    def test_save_creates_config_file(self, tmp_path):
        config = Config(config_dir=tmp_path)
        config.azure_connection_string = "test-conn-string"
        config.save()
        config_file = tmp_path / "config.yaml"
        assert config_file.exists()
        data = yaml.safe_load(config_file.read_text())
        assert data["azure_connection_string"] == "test-conn-string"

    def test_load_reads_config_file(self, tmp_path):
        config_file = tmp_path / "config.yaml"
        config_file.write_text(
            yaml.dump(
                {
                    "device_id": "my-device",
                    "azure_connection_string": "loaded-conn",
                    "poll_interval_ms": 1000,
                    "max_content_size_kb": 5120,
                    "content_types": ["text"],
                }
            )
        )
        config = Config(config_dir=tmp_path)
        config.load()
        assert config.device_id == "my-device"
        assert config.azure_connection_string == "loaded-conn"
        assert config.poll_interval_ms == 1000
        assert config.content_types == ["text"]

    def test_load_missing_file_uses_defaults(self, tmp_path):
        config = Config(config_dir=tmp_path)
        config.load()  # should not raise
        assert config.poll_interval_ms == 500

    def test_config_dir_created_on_save(self, tmp_path):
        nested = tmp_path / "sub" / "dir"
        config = Config(config_dir=nested)
        config.save()
        assert nested.exists()
        assert (nested / "config.yaml").exists()

    def test_default_config_dir(self):
        expected = Path.home() / ".copy-sync"
        assert DEFAULT_CONFIG_DIR == expected
