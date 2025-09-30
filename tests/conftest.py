"""Pytest configuration and shared fixtures for go-upgrader tests."""

import os
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch
import pytest
import yaml


@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def sample_config():
    """Sample configuration for testing."""
    return {
        "semver_policy": "minor",
        "max_go_version": "1.24.6",
        "upgrade_strategy": "sequential",
        "test_commands": ["go", "test", "./..."],
        "protection": {
            "preserve_manual_directives": True,
            "preserve_comments": True,
            "backup_go_mod": True
        }
    }


@pytest.fixture
def sample_go_mod():
    """Sample go.mod content for testing."""
    return """module example.com/test

go 1.21

require (
    github.com/example/dep v1.0.0
    github.com/another/dep v2.1.0
)

replace github.com/example/dep => github.com/example/dep v1.1.0
"""


@pytest.fixture
def sample_go_list_output():
    """Sample go list -m -u -json output for testing."""
    return [
        {
            "Path": "github.com/example/dep",
            "Version": "v1.0.0",
            "Indirect": False,
            "Update": {"Version": "v1.1.0"}
        },
        {
            "Path": "github.com/another/dep",
            "Version": "v2.1.0",
            "Indirect": False,
            "Update": {"Version": "v2.2.0"}
        }
    ]


@pytest.fixture
def mock_subprocess_run():
    """Mock subprocess.run for testing."""
    with patch('subprocess.run') as mock_run:
        # Default successful response
        mock_run.return_value = Mock(
            returncode=0,
            stdout="test output",
            stderr=""
        )
        yield mock_run


@pytest.fixture
def mock_file_operations():
    """Mock file operations for testing."""
    with patch('builtins.open', create=True) as mock_open:
        yield mock_open


@pytest.fixture
def mock_os_operations():
    """Mock OS operations for testing."""
    with patch('os.environ', {'GOWORK': 'off', 'CGO_ENABLED': '0'}), \
         patch('os.makedirs') as mock_makedirs:
        yield mock_makedirs
