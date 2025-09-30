"""Tests for module operation functions."""

import pytest
import json
from unittest.mock import patch, Mock
import sys
from pathlib import Path

# Import the functions we want to test
sys.path.insert(0, str(Path(__file__).parent.parent))
from llm_upgrader import stream_go_list_updates, pick_module, get_all_upgradeable_modules


class TestStreamGoListUpdates:
    """Test go list updates streaming functionality."""

    def test_stream_go_list_updates_single(self, mock_subprocess_run):
        """Test streaming single JSON object."""
        sample_output = '{"Path": "github.com/example/dep", "Version": "v1.0.0", "Update": {"Version": "v1.1.0"}}'
        mock_subprocess_run.return_value = Mock(returncode=0, stdout=sample_output, stderr="")
        
        results = list(stream_go_list_updates())
        
        assert len(results) == 1
        assert results[0]["Path"] == "github.com/example/dep"
        assert results[0]["Version"] == "v1.0.0"
        assert results[0]["Update"]["Version"] == "v1.1.0"

    def test_stream_go_list_updates_multiple(self, mock_subprocess_run):
        """Test streaming multiple JSON objects."""
        sample_output = '''{"Path": "github.com/example/dep1", "Version": "v1.0.0", "Update": {"Version": "v1.1.0"}}
{"Path": "github.com/example/dep2", "Version": "v2.0.0", "Update": {"Version": "v2.1.0"}}'''
        mock_subprocess_run.return_value = Mock(returncode=0, stdout=sample_output, stderr="")
        
        results = list(stream_go_list_updates())
        
        assert len(results) == 2
        assert results[0]["Path"] == "github.com/example/dep1"
        assert results[1]["Path"] == "github.com/example/dep2"

    def test_stream_go_list_updates_with_whitespace(self, mock_subprocess_run):
        """Test streaming with whitespace between objects."""
        sample_output = '''  {"Path": "dep1", "Version": "v1.0.0", "Update": {"Version": "v1.1.0"}}
  
{"Path": "dep2", "Version": "v2.0.0", "Update": {"Version": "v2.1.0"}}  '''
        mock_subprocess_run.return_value = Mock(returncode=0, stdout=sample_output, stderr="")
        
        results = list(stream_go_list_updates())
        
        assert len(results) == 2
        assert results[0]["Path"] == "dep1"
        assert results[1]["Path"] == "dep2"


class TestPickModule:
    """Test module picking functionality."""

    def test_pick_module_with_target(self, mock_subprocess_run):
        """Test picking a specific module."""
        sample_output = '''{"Path": "github.com/example/dep1", "Version": "v1.0.0", "Update": {"Version": "v1.1.0"}}
{"Path": "github.com/example/dep2", "Version": "v2.0.0", "Update": {"Version": "v2.1.0"}}'''
        mock_subprocess_run.return_value = Mock(returncode=0, stdout=sample_output, stderr="")
        
        result = pick_module("github.com/example/dep1", "minor")
        
        assert result is not None
        assert result["path"] == "github.com/example/dep1"
        assert result["current"] == "v1.0.0"
        assert result["update"] == "v1.1.0"

    def test_pick_module_no_target(self, mock_subprocess_run):
        """Test picking first available module."""
        sample_output = '''{"Path": "github.com/example/dep1", "Version": "v1.0.0", "Update": {"Version": "v1.1.0"}, "Indirect": false}
{"Path": "github.com/example/dep2", "Version": "v2.0.0", "Update": {"Version": "v2.1.0"}, "Indirect": true}'''
        mock_subprocess_run.return_value = Mock(returncode=0, stdout=sample_output, stderr="")
        
        result = pick_module(None, "minor")
        
        assert result is not None
        assert result["path"] == "github.com/example/dep1"  # Should pick first direct dependency

    def test_pick_module_policy_filtering(self, mock_subprocess_run):
        """Test that policy filtering works correctly."""
        sample_output = '''{"Path": "github.com/example/dep", "Version": "v1.0.0", "Update": {"Version": "v2.0.0"}}'''
        mock_subprocess_run.return_value = Mock(returncode=0, stdout=sample_output, stderr="")
        
        result = pick_module(None, "minor")  # Major upgrade should be filtered out
        
        assert result is None

    def test_pick_module_no_updates(self, mock_subprocess_run):
        """Test when no modules have updates."""
        sample_output = '''{"Path": "github.com/example/dep", "Version": "v1.0.0"}'''
        mock_subprocess_run.return_value = Mock(returncode=0, stdout=sample_output, stderr="")
        
        result = pick_module(None, "minor")
        
        assert result is None


class TestGetAllUpgradeableModules:
    """Test getting all upgradeable modules."""

    def test_get_all_upgradeable_modules_basic(self, mock_subprocess_run):
        """Test basic functionality of getting all upgradeable modules."""
        sample_output = '''{"Path": "github.com/example/dep1", "Version": "v1.0.0", "Update": {"Version": "v1.1.0"}, "Indirect": false}
{"Path": "github.com/example/dep2", "Version": "v2.0.0", "Update": {"Version": "v2.1.0"}, "Indirect": true}'''
        mock_subprocess_run.return_value = Mock(returncode=0, stdout=sample_output, stderr="")
        
        modules, skipped = get_all_upgradeable_modules("minor", include_indirect=False)
        
        assert len(modules) == 1  # Only direct dependency
        assert modules[0]["path"] == "github.com/example/dep1"
        assert len(skipped) == 0

    def test_get_all_upgradeable_modules_with_indirect(self, mock_subprocess_run):
        """Test getting all modules including indirect dependencies."""
        sample_output = '''{"Path": "github.com/example/dep1", "Version": "v1.0.0", "Update": {"Version": "v1.1.0"}, "Indirect": false}
{"Path": "github.com/example/dep2", "Version": "v2.0.0", "Update": {"Version": "v2.1.0"}, "Indirect": true}'''
        mock_subprocess_run.return_value = Mock(returncode=0, stdout=sample_output, stderr="")
        
        modules, skipped = get_all_upgradeable_modules("minor", include_indirect=True)
        
        assert len(modules) == 2  # Both direct and indirect
        assert modules[0]["path"] == "github.com/example/dep1"
        assert modules[1]["path"] == "github.com/example/dep2"
        assert modules[1]["indirect"] is True

    def test_get_all_upgradeable_modules_go_version_constraint(self, mock_subprocess_run):
        """Test Go version constraint filtering."""
        # Mock the go list command for modules
        def mock_run_side_effect(cmd, **kwargs):
            if cmd == ["go", "list", "-m", "-u", "-json", "all"]:
                return Mock(returncode=0, stdout='''{"Path": "github.com/example/dep", "Version": "v1.0.0", "Update": {"Version": "v1.1.0"}, "Indirect": false}''', stderr="")
            elif cmd == ["go", "list", "-m", "-f", "{{.GoVersion}}", "github.com/example/dep@v1.1.0"]:
                return Mock(returncode=0, stdout="go1.25.0", stderr="")
            else:
                return Mock(returncode=0, stdout="", stderr="")
        
        mock_subprocess_run.side_effect = mock_run_side_effect
        
        modules, skipped = get_all_upgradeable_modules("minor", max_go_version="1.24.6", include_indirect=False)
        
        assert len(modules) == 0  # Module requires Go 1.25.0, but max is 1.24.6
        assert len(skipped) == 1
        assert skipped[0]["path"] == "github.com/example/dep"
        assert skipped[0]["required_go"] == "go1.25.0"
        assert skipped[0]["max_go"] == "1.24.6"
