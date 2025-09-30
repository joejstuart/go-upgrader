"""Tests for file operation functions."""

import pytest
from unittest.mock import patch, mock_open, Mock
import sys
from pathlib import Path

# Import the functions we want to test
sys.path.insert(0, str(Path(__file__).parent.parent))
from llm_upgrader import (
    read_protection_comments, 
    backup_go_mod_file, 
    restore_all_directives,
    go_bump
)


class TestReadProtectionComments:
    """Test reading protection comments from go.mod."""

    def test_read_protection_comments_success(self):
        """Test reading protection comments successfully."""
        go_mod_content = """module example.com/test

go 1.21

// LLM_UPGRADER_PROTECTION: preserve_replace_directives
// LLM_UPGRADER_PROTECTION: preserve_comments
// LLM_UPGRADER_PROTECTION: backup_go_mod

require (
    github.com/example/dep v1.0.0
)
"""
        with patch('llm_upgrader.open', mock_open(read_data=go_mod_content)):
            result = read_protection_comments()
            
            assert result["preserve_replace_directives"] is True
            assert result["preserve_comments"] is True
            assert result["backup_go_mod"] is True

    def test_read_protection_comments_no_file(self):
        """Test reading protection comments when go.mod doesn't exist."""
        with patch('llm_upgrader.open', side_effect=FileNotFoundError):
            result = read_protection_comments()
            assert result == {}

    def test_read_protection_comments_no_protection(self):
        """Test reading protection comments when no protection comments exist."""
        go_mod_content = """module example.com/test

go 1.21

require (
    github.com/example/dep v1.0.0
)
"""
        with patch('llm_upgrader.open', mock_open(read_data=go_mod_content)):
            result = read_protection_comments()
            assert result == {}


class TestBackupGoModFile:
    """Test backing up go.mod file."""

    def test_backup_go_mod_file_success(self, temp_dir, sample_go_mod):
        """Test successful backup of go.mod file."""
        go_mod_path = temp_dir / "go.mod"
        go_mod_path.write_text(sample_go_mod)
        
        with patch('llm_upgrader.open', mock_open(read_data=sample_go_mod)):
            with patch('os.makedirs') as mock_makedirs:
                backup_go_mod_file()
                
                # Verify backup directory was created
                mock_makedirs.assert_called_once_with("go-mod-backup", exist_ok=True)

    def test_backup_go_mod_file_no_file(self):
        """Test backup when go.mod doesn't exist."""
        with patch('llm_upgrader.open', side_effect=FileNotFoundError):
            # Should not raise an exception
            backup_go_mod_file()


class TestRestoreAllDirectives:
    """Test restoring all directives."""

    def test_restore_all_directives_success(self):
        """Test successful restoration of directives."""
        current_content = """module example.com/test

go 1.21

require (
    github.com/example/dep v1.0.0
)
"""
        backup_directives = {
            'go': ['go 1.21'],
            'replace': ['replace github.com/example/dep => github.com/example/dep v1.1.0'],
            'comments': ['// LLM_UPGRADER_PROTECTION: preserve_replace_directives']
        }
        
        def mock_open_side_effect(filename, mode='r'):
            if filename == "go.mod" and mode == "r":
                return mock_open(read_data=current_content)()
            elif filename == "go.mod" and mode == "a":
                return mock_open(read_data="")()
            elif filename == "go-mod-backup/directives_go.txt":
                return mock_open(read_data="go 1.21")()
            elif filename == "go-mod-backup/directives_replace.txt":
                return mock_open(read_data="replace github.com/example/dep => github.com/example/dep v1.1.0")()
            elif filename == "go-mod-backup/directives_comments.txt":
                return mock_open(read_data="// LLM_UPGRADER_PROTECTION: preserve_replace_directives")()
            else:
                return mock_open(read_data="")()
        
        with patch('llm_upgrader.open', side_effect=mock_open_side_effect):
            with patch('builtins.print') as mock_print:
                restore_all_directives()
                
                # Verify that restoration was attempted
                mock_print.assert_called()

    def test_restore_all_directives_no_backup(self):
        """Test restoration when no backup files exist."""
        current_content = """module example.com/test

go 1.21
"""
        
        with patch('llm_upgrader.open', mock_open(read_data=current_content)):
            with patch('builtins.print') as mock_print:
                restore_all_directives()
                
                # Should not print any restoration messages
                mock_print.assert_not_called()


class TestGoBump:
    """Test go bump functionality."""

    def test_go_bump_success(self, mock_subprocess_run):
        """Test successful go bump operation."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="", stderr="")
        
        with patch('llm_upgrader.backup_go_mod_file') as mock_backup:
            with patch('llm_upgrader.restore_all_directives') as mock_restore:
                go_bump("github.com/example/dep", "v1.1.0")
                
                # Verify go get and go mod tidy were called
                assert mock_subprocess_run.call_count == 2
                mock_backup.assert_called_once()
                mock_restore.assert_called_once()

    def test_go_bump_without_backup(self, mock_subprocess_run):
        """Test go bump without backup."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="", stderr="")
        
        with patch('llm_upgrader.restore_all_directives') as mock_restore:
            go_bump("github.com/example/dep", "v1.1.0", backup_go_mod=False)
            
            # Verify go get and go mod tidy were called
            assert mock_subprocess_run.call_count == 2
            mock_restore.assert_called_once()

    def test_go_bump_without_restore(self, mock_subprocess_run):
        """Test go bump without restoring directives."""
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="", stderr="")
        
        with patch('llm_upgrader.backup_go_mod_file') as mock_backup:
            go_bump("github.com/example/dep", "v1.1.0", preserve_manual_directives=False)
            
            # Verify go get and go mod tidy were called
            assert mock_subprocess_run.call_count == 2
            mock_backup.assert_called_once()
