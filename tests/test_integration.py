"""Integration tests for the main functionality."""

import pytest
from unittest.mock import patch, Mock, mock_open
import sys
from pathlib import Path

# Import the main function
sys.path.insert(0, str(Path(__file__).parent.parent))
from llm_upgrader import main


class TestMainIntegration:
    """Integration tests for the main function."""

    def test_main_dry_run_single_strategy(self, mock_subprocess_run, sample_config):
        """Test main function with dry-run and single strategy."""
        # Mock go env check
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="", stderr="")
        
        # Mock go list output
        def mock_run_side_effect(cmd, **kwargs):
            if cmd == ["go", "env"]:
                return Mock(returncode=0, stdout="", stderr="")
            elif cmd == ["go", "list", "-m", "-u", "-json", "all"]:
                return Mock(returncode=0, stdout='''{"Path": "github.com/example/dep", "Version": "v1.0.0", "Update": {"Version": "v1.1.0"}, "Indirect": false}''', stderr="")
            else:
                return Mock(returncode=0, stdout="", stderr="")
        
        mock_subprocess_run.side_effect = mock_run_side_effect
        
        with patch('llm_upgrader.load_config', return_value=sample_config):
            with patch('sys.argv', ['llm_upgrader.py', '--dry-run', '--strategy', 'single']):
                with pytest.raises(SystemExit) as exc_info:
                    main()
                
                # Should exit with code 0 for dry run
                assert exc_info.value.code == 0

    def test_main_dry_run_sequential_strategy(self, mock_subprocess_run, sample_config):
        """Test main function with dry-run and sequential strategy."""
        # Mock go env check
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="", stderr="")
        
        # Mock go list output
        def mock_run_side_effect(cmd, **kwargs):
            if cmd == ["go", "env"]:
                return Mock(returncode=0, stdout="", stderr="")
            elif cmd == ["go", "list", "-m", "-u", "-json", "all"]:
                return Mock(returncode=0, stdout='''{"Path": "github.com/example/dep", "Version": "v1.0.0", "Update": {"Version": "v1.1.0"}, "Indirect": false}''', stderr="")
            else:
                return Mock(returncode=0, stdout="", stderr="")
        
        mock_subprocess_run.side_effect = mock_run_side_effect
        
        with patch('llm_upgrader.load_config', return_value=sample_config):
            with patch('sys.argv', ['llm_upgrader.py', '--dry-run', '--strategy', 'sequential']):
                with pytest.raises(SystemExit) as exc_info:
                    main()
                
                # Should exit with code 0 for dry run
                assert exc_info.value.code == 0

    def test_main_go_not_found(self, mock_subprocess_run, sample_config):
        """Test main function when go command is not found."""
        mock_subprocess_run.return_value = Mock(returncode=1, stdout="", stderr="go: command not found")
        
        with patch('llm_upgrader.load_config', return_value=sample_config):
            with patch('sys.argv', ['llm_upgrader.py', '--dry-run']):
                with pytest.raises(SystemExit) as exc_info:
                    main()
                
                # Should exit with code 2 for go not found
                assert exc_info.value.code == 2

    def test_main_single_strategy_success(self, mock_subprocess_run, sample_config):
        """Test main function with single strategy and successful upgrade."""
        # Mock go env check
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="", stderr="")
        
        # Mock go list output
        def mock_run_side_effect(cmd, **kwargs):
            if cmd == ["go", "env"]:
                return Mock(returncode=0, stdout="", stderr="")
            elif cmd == ["go", "list", "-m", "-u", "-json", "all"]:
                return Mock(returncode=0, stdout='''{"Path": "github.com/example/dep", "Version": "v1.0.0", "Update": {"Version": "v1.1.0"}, "Indirect": false}''', stderr="")
            else:
                return Mock(returncode=0, stdout="", stderr="")
        
        mock_subprocess_run.side_effect = mock_run_side_effect
        
        with patch('llm_upgrader.load_config', return_value=sample_config):
            with patch('llm_upgrader.go_bump') as mock_go_bump:
                with patch('llm_upgrader.run_test_commands', return_value=(True, "success")):
                    with patch('sys.argv', ['llm_upgrader.py', '--strategy', 'single']):
                        with pytest.raises(SystemExit) as exc_info:
                            main()
                        
                        # Should exit with code 0 for success
                        assert exc_info.value.code == 0
                        mock_go_bump.assert_called_once()

    def test_main_single_strategy_test_failure(self, mock_subprocess_run, sample_config):
        """Test main function with single strategy and test failure."""
        # Mock go env check
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="", stderr="")
        
        # Mock go list output
        def mock_run_side_effect(cmd, **kwargs):
            if cmd == ["go", "env"]:
                return Mock(returncode=0, stdout="", stderr="")
            elif cmd == ["go", "list", "-m", "-u", "-json", "all"]:
                return Mock(returncode=0, stdout='''{"Path": "github.com/example/dep", "Version": "v1.0.0", "Update": {"Version": "v1.1.0"}, "Indirect": false}''', stderr="")
            else:
                return Mock(returncode=0, stdout="", stderr="")
        
        mock_subprocess_run.side_effect = mock_run_side_effect
        
        with patch('llm_upgrader.load_config', return_value=sample_config):
            with patch('llm_upgrader.go_bump') as mock_go_bump:
                with patch('llm_upgrader.run_test_commands', return_value=(False, "test failure")):
                    with patch('llm_upgrader.print_llm_prompt') as mock_print_prompt:
                        with patch('sys.argv', ['llm_upgrader.py', '--strategy', 'single']):
                            with pytest.raises(SystemExit) as exc_info:
                                main()
                            
                            # Should exit with code 1 for test failure
                            assert exc_info.value.code == 1
                            mock_print_prompt.assert_called_once()

    def test_main_no_upgradeable_modules(self, mock_subprocess_run, sample_config):
        """Test main function when no upgradeable modules are found."""
        # Mock go env check
        mock_subprocess_run.return_value = Mock(returncode=0, stdout="", stderr="")
        
        # Mock go list output with no updates
        def mock_run_side_effect(cmd, **kwargs):
            if cmd == ["go", "env"]:
                return Mock(returncode=0, stdout="", stderr="")
            elif cmd == ["go", "list", "-m", "-u", "-json", "all"]:
                return Mock(returncode=0, stdout='''{"Path": "github.com/example/dep", "Version": "v1.0.0", "Indirect": false}''', stderr="")
            else:
                return Mock(returncode=0, stdout="", stderr="")
        
        mock_subprocess_run.side_effect = mock_run_side_effect
        
        with patch('llm_upgrader.load_config', return_value=sample_config):
            with patch('sys.argv', ['llm_upgrader.py', '--strategy', 'single']):
                with pytest.raises(SystemExit) as exc_info:
                    main()
                
                # Should exit with code 0 when no modules to upgrade
                assert exc_info.value.code == 0
