"""Configuration management for go-upgrader."""

import os
from pathlib import Path
from typing import Dict, Any, Optional
import yaml


class Config:
    """Configuration manager for go-upgrader."""
    
    def __init__(self, config_path: Optional[str] = None):
        """Initialize configuration.
        
        Args:
            config_path: Path to configuration file. Defaults to 'upgradebot.yaml'.
        """
        self.config_path = config_path or "upgradebot.yaml"
        self._config: Dict[str, Any] = {}
        self._load_config()
    
    def _load_config(self) -> None:
        """Load configuration from file."""
        try:
            with open(self.config_path, 'r') as f:
                self._config = yaml.safe_load(f) or {}
        except FileNotFoundError:
            self._config = {}
        except yaml.YAMLError as e:
            raise ValueError(f"Invalid YAML in {self.config_path}: {e}")
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get configuration value.
        
        Args:
            key: Configuration key.
            default: Default value if key not found.
            
        Returns:
            Configuration value or default.
        """
        return self._config.get(key, default)
    
    def get_semver_policy(self) -> str:
        """Get semantic versioning policy."""
        return self.get("semver_policy", "minor")
    
    def get_test_commands(self) -> list[str]:
        """Get test commands."""
        return self.get("test_commands", ["go", "test", "./..."])
    
    def get_upgrade_strategy(self) -> str:
        """Get upgrade strategy."""
        return self.get("upgrade_strategy", "single")
    
    def get_max_go_version(self) -> Optional[str]:
        """Get maximum Go version constraint."""
        return self.get("max_go_version")
    
    def get_protection_settings(self) -> Dict[str, bool]:
        """Get protection settings."""
        return self.get("protection", {
            "preserve_manual_directives": True,
            "preserve_comments": True,
            "backup_go_mod": True
        })
