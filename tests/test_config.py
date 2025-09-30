"""Tests for configuration loading functionality."""

import pytest
import yaml
from pathlib import Path
from unittest.mock import patch, mock_open

# Import the functions we want to test
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from go_upgrader.config import Config


class TestConfig:
    """Test configuration loading functionality."""

    def test_config_success(self, temp_dir, sample_config):
        """Test successful configuration loading."""
        config_file = temp_dir / "upgradebot.yaml"
        with open(config_file, 'w') as f:
            yaml.dump(sample_config, f)
        
        config = Config(str(config_file))
        assert config.get_semver_policy() == sample_config["semver_policy"]
        assert config.get_test_commands() == sample_config["test_commands"]
        assert config.get_upgrade_strategy() == sample_config["upgrade_strategy"]

    def test_config_file_not_found(self):
        """Test configuration loading when file doesn't exist."""
        config = Config("nonexistent.yaml")
        assert config.get_semver_policy() == "minor"  # default
        assert config.get_test_commands() == ["go", "test", "./..."]  # default

    def test_config_empty_file(self):
        """Test configuration loading with empty file."""
        with patch('go_upgrader.config.open', mock_open(read_data="")):
            config = Config("empty.yaml")
            assert config.get_semver_policy() == "minor"  # default

    def test_config_invalid_yaml(self):
        """Test configuration loading with invalid YAML."""
        invalid_yaml = "invalid: yaml: content: ["
        with patch('go_upgrader.config.open', mock_open(read_data=invalid_yaml)):
            with pytest.raises(ValueError):
                Config("invalid.yaml")