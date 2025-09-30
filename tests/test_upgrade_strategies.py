"""Tests for upgrade strategy functions."""

import pytest
from unittest.mock import patch, Mock
import sys
from pathlib import Path

# Import the functions we want to test
sys.path.insert(0, str(Path(__file__).parent.parent))
from llm_upgrader import (
    upgrade_all_modules_batch,
    upgrade_all_modules_sequential,
    run_test_commands,
    print_llm_prompt
)


class TestUpgradeAllModulesBatch:
    """Test batch upgrade functionality."""

    def test_upgrade_all_modules_batch_success(self, mock_subprocess_run):
        """Test successful batch upgrade."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="", stderr="")
        
        modules = [
            {"path": "github.com/example/dep1", "update": "v1.1.0"},
            {"path": "github.com/example/dep2", "update": "v2.1.0"}
        ]
        
        with patch('llm_upgrader.go_bump') as mock_go_bump:
            success, message = upgrade_all_modules_batch(modules)
            
            assert success is True
            assert message == "All modules upgraded successfully"
            assert mock_go_bump.call_count == 2

    def test_upgrade_all_modules_batch_failure(self, mock_subprocess_run):
        """Test batch upgrade failure."""
        mock_subprocess_run.return_value = Mock(returncode=1, stdout="", stderr="")
        
        modules = [{"path": "github.com/example/dep", "update": "v1.1.0"}]
        
        with patch('llm_upgrader.go_bump', side_effect=Exception("Upgrade failed")):
            success, message = upgrade_all_modules_batch(modules)
            
            assert success is False
            assert "Batch upgrade failed" in message


class TestUpgradeAllModulesSequential:
    """Test sequential upgrade functionality."""

    def test_upgrade_all_modules_sequential_success(self, mock_subprocess_run):
        """Test successful sequential upgrade."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="", stderr="")
        
        modules = [
            {"path": "github.com/example/dep1", "current": "v1.0.0", "update": "v1.1.0"},
            {"path": "github.com/example/dep2", "current": "v2.0.0", "update": "v2.1.0"}
        ]
        test_commands = ["go", "test", "./..."]
        
        with patch('llm_upgrader.go_bump') as mock_go_bump:
            with patch('llm_upgrader.run_test_commands', return_value=(True, "success")):
                successful, failed = upgrade_all_modules_sequential(modules, test_commands, 300)
                
                assert len(successful) == 2
                assert len(failed) == 0
                assert mock_go_bump.call_count == 2

    def test_upgrade_all_modules_sequential_test_failure(self, mock_subprocess_run):
        """Test sequential upgrade with test failure."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="", stderr="")
        
        modules = [
            {"path": "github.com/example/dep1", "current": "v1.0.0", "update": "v1.1.0"},
            {"path": "github.com/example/dep2", "current": "v2.0.0", "update": "v2.1.0"}
        ]
        test_commands = ["go", "test", "./..."]
        
        with patch('llm_upgrader.go_bump') as mock_go_bump:
            with patch('llm_upgrader.run_test_commands', return_value=(False, "test failure")):
                successful, failed = upgrade_all_modules_sequential(modules, test_commands, 300)
                
                assert len(successful) == 0
                assert len(failed) == 1
                assert failed[0]["module"]["path"] == "github.com/example/dep1"

    def test_upgrade_all_modules_sequential_go_bump_failure(self, mock_subprocess_run):
        """Test sequential upgrade with go_bump failure."""
        modules = [{"path": "github.com/example/dep", "current": "v1.0.0", "update": "v1.1.0"}]
        test_commands = ["go", "test", "./..."]
        
        with patch('llm_upgrader.go_bump', side_effect=Exception("go get failed")):
            successful, failed = upgrade_all_modules_sequential(modules, test_commands, 300)
            
            assert len(successful) == 0
            assert len(failed) == 1
            assert "go get/tidy failed" in failed[0]["logs"]


class TestRunTestCommands:
    """Test test command execution."""

    def test_run_test_commands_success(self, mock_subprocess_run):
        """Test successful test command execution."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="test passed", stderr="")
        
        test_commands = ["go", "test", "./..."]
        success, logs = run_test_commands(test_commands, 300)
        
        assert success is True
        assert "test passed" in logs
        assert mock_subprocess_run.call_count == 1

    def test_run_test_commands_multiple_commands(self, mock_subprocess_run):
        """Test running multiple test commands."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="success", stderr="")
        
        test_commands = ["go", "test", "./...", "go", "vet", "./..."]
        success, logs = run_test_commands(test_commands, 300)
        
        assert success is True
        assert mock_subprocess_run.call_count == 2

    def test_run_test_commands_failure(self, mock_subprocess_run):
        """Test test command execution failure."""
        mock_subprocess_run.return_value = Mock(returncode=1, stdout="test failed", stderr="error")
        
        test_commands = ["go", "test", "./..."]
        success, logs = run_test_commands(test_commands, 300)
        
        assert success is False
        assert "test failed" in logs
        assert "error" in logs


class TestPrintLlmPrompt:
    """Test LLM prompt generation."""

    def test_print_llm_prompt_basic(self):
        """Test basic LLM prompt generation."""
        with patch('builtins.print') as mock_print:
            print_llm_prompt("github.com/example/dep", "v1.0.0", "v1.1.0", "test error logs")
            
            mock_print.assert_called_once()
            prompt = mock_print.call_args[0][0]
            assert "github.com/example/dep" in prompt
            assert "v1.0.0" in prompt
            assert "v1.1.0" in prompt
            assert "test error logs" in prompt

    def test_print_llm_prompt_truncated_logs(self):
        """Test LLM prompt with truncated logs."""
        long_logs = "x" * 4000  # Longer than 3000 character limit
        
        with patch('builtins.print') as mock_print:
            print_llm_prompt("github.com/example/dep", "v1.0.0", "v1.1.0", long_logs)
            
            mock_print.assert_called_once()
            prompt = mock_print.call_args[0][0]
            assert "... (truncated)" in prompt
            assert len(prompt) < len(long_logs) + 1000  # Should be significantly shorter
