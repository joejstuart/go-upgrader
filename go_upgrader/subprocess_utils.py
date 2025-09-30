"""Subprocess utility functions for go-upgrader."""

import os
import subprocess
import sys
from typing import List, Optional, Dict, Any


class SubprocessRunner:
    """Subprocess runner with configurable environment and options."""
    
    def __init__(self, env: Optional[Dict[str, str]] = None):
        """Initialize subprocess runner.
        
        Args:
            env: Environment variables to use. Defaults to modified Go environment.
        """
        self.env = env or self._get_go_env()
    
    def _get_go_env(self) -> Dict[str, str]:
        """Get Go environment with disabled features."""
        env = os.environ.copy()
        env.update({
            "GOWORK": "off",
            "CGO_ENABLED": "0"
        })
        return env
    
    def run(self, 
            cmd: List[str], 
            timeout: Optional[int] = None, 
            capture: bool = False, 
            check: bool = False) -> subprocess.CompletedProcess:
        """Run subprocess command.
        
        Args:
            cmd: Command to run.
            timeout: Timeout in seconds.
            capture: Whether to capture output.
            check: Whether to raise exception on non-zero exit.
            
        Returns:
            CompletedProcess result.
            
        Raises:
            subprocess.CalledProcessError: If check=True and command fails.
        """
        kwargs: Dict[str, Any] = {"env": self.env}
        
        if capture:
            kwargs["capture_output"] = True
            kwargs["text"] = True
        
        if timeout:
            kwargs["timeout"] = timeout
        
        result = subprocess.run(cmd, **kwargs)
        
        if check and result.returncode != 0:
            if capture:
                sys.stderr.write(result.stdout + result.stderr)
            raise subprocess.CalledProcessError(result.returncode, cmd)
        
        return result


# Global runner instance for backward compatibility
_runner = SubprocessRunner()


def run(cmd: List[str], 
        timeout: Optional[int] = None, 
        capture: bool = False, 
        check: bool = False) -> subprocess.CompletedProcess:
    """Run subprocess command using global runner.
    
    Args:
        cmd: Command to run.
        timeout: Timeout in seconds.
        capture: Whether to capture output.
        check: Whether to raise exception on non-zero exit.
        
    Returns:
        CompletedProcess result.
    """
    return _runner.run(cmd, timeout, capture, check)
