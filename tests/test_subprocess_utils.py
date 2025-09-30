"""Tests for subprocess utility functions."""

import pytest
import subprocess
from unittest.mock import patch, Mock
import sys
from pathlib import Path

# Import the functions we want to test
sys.path.insert(0, str(Path(__file__).parent.parent))
from go_upgrader.subprocess_utils import run, SubprocessRunner


class TestSubprocessRunner:
    """Test subprocess runner functionality."""

    def test_run_success(self, mock_subprocess_run):
        """Test successful subprocess execution."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="success", stderr="")
        
        result = run(["echo", "test"])
        
        assert result.returncode == 0
        assert result.stdout == "success"
        mock_subprocess_run.assert_called_once()

    def test_run_with_capture(self, mock_subprocess_run):
        """Test subprocess execution with capture_output."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="captured", stderr="")
        
        result = run(["echo", "test"], capture=True)
        
        assert result.returncode == 0
        assert result.stdout == "captured"
        # Verify subprocess.run was called with correct kwargs
        call_kwargs = mock_subprocess_run.call_args[1]
        assert call_kwargs["capture_output"] is True
        assert call_kwargs["text"] is True

    def test_run_with_timeout(self, mock_subprocess_run):
        """Test subprocess execution with timeout."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="timeout", stderr="")
        
        result = run(["sleep", "1"], timeout=5)
        
        assert result.returncode == 0
        call_kwargs = mock_subprocess_run.call_args[1]
        assert call_kwargs["timeout"] == 5

    def test_run_with_check_success(self, mock_subprocess_run):
        """Test subprocess execution with check=True and success."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="success", stderr="")
        
        result = run(["echo", "test"], check=True)
        
        assert result.returncode == 0

    def test_run_with_check_failure(self, mock_subprocess_run):
        """Test subprocess execution with check=True and failure."""
        mock_subprocess_run.return_value = Mock(returncode=1, stdout="error", stderr="stderr")
        
        with pytest.raises(subprocess.CalledProcessError):
            run(["false"], check=True)

    def test_run_with_check_failure_and_capture(self, mock_subprocess_run):
        """Test subprocess execution with check=True, failure, and capture."""
        mock_subprocess_run.return_value = Mock(returncode=1, stdout="error", stderr="stderr")
        
        with patch('sys.stderr.write') as mock_stderr:
            with pytest.raises(subprocess.CalledProcessError):
                run(["false"], check=True, capture=True)
            
            # Verify stderr was written
            mock_stderr.assert_called_with("errorstderr")

    def test_run_environment_variables(self, mock_subprocess_run):
        """Test that environment variables are passed correctly."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="", stderr="")
        
        run(["echo", "test"])
        
        call_kwargs = mock_subprocess_run.call_args[1]
        assert "env" in call_kwargs
        env = call_kwargs["env"]
        assert env["GOWORK"] == "off"
        assert env["CGO_ENABLED"] == "0"


class TestSubprocessRunnerClass:
    """Test SubprocessRunner class directly."""

    def test_subprocess_runner_initialization(self):
        """Test SubprocessRunner initialization."""
        runner = SubprocessRunner()
        assert runner.env["GOWORK"] == "off"
        assert runner.env["CGO_ENABLED"] == "0"

    def test_subprocess_runner_custom_env(self):
        """Test SubprocessRunner with custom environment."""
        custom_env = {"CUSTOM_VAR": "value"}
        runner = SubprocessRunner(custom_env)
        assert runner.env["CUSTOM_VAR"] == "value"