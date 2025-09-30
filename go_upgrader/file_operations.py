"""File operation functions for go-upgrader."""

import os
from pathlib import Path
from typing import Dict, Any, Optional
from .subprocess_utils import run


class GoModManager:
    """Manager for go.mod file operations."""
    
    def __init__(self, go_mod_path: str = "go.mod"):
        """Initialize go.mod manager.
        
        Args:
            go_mod_path: Path to go.mod file.
        """
        self.go_mod_path = Path(go_mod_path)
        self.backup_dir = Path("go-mod-backup")
    
    def read_protection_comments(self) -> Dict[str, bool]:
        """Read protection comments from go.mod file.
        
        Returns:
            Dictionary of protection settings.
        """
        try:
            content = self.go_mod_path.read_text()
            protection = {}
            
            for line in content.split('\n'):
                if 'LLM_UPGRADER_PROTECTION:' in line:
                    if 'preserve_replace_directives' in line:
                        protection['preserve_replace_directives'] = True
                    if 'preserve_comments' in line:
                        protection['preserve_comments'] = True
                    if 'backup_go_mod' in line:
                        protection['backup_go_mod'] = True
            
            return protection
        except FileNotFoundError:
            return {}
    
    def backup_go_mod_file(self) -> None:
        """Backup go.mod and extract all manual directives for restoration."""
        try:
            content = self.go_mod_path.read_text()
            
            # Extract all manual directives that need protection
            directives = {
                'go': [],
                'toolchain': [],
                'replace': [],
                'exclude': [],
                'retract': [],
                'comments': []
            }
            
            for line in content.split('\n'):
                line_stripped = line.strip()
                if line_stripped.startswith('go '):
                    directives['go'].append(line)
                elif line_stripped.startswith('toolchain '):
                    directives['toolchain'].append(line)
                elif line_stripped.startswith('replace '):
                    directives['replace'].append(line)
                elif line_stripped.startswith('exclude '):
                    directives['exclude'].append(line)
                elif line_stripped.startswith('retract '):
                    directives['retract'].append(line)
                elif line_stripped.startswith('//') and 'LLM_UPGRADER_PROTECTION' in line:
                    directives['comments'].append(line)
            
            # Save to backup file
            backup_file = self.go_mod_path.with_suffix('.backup')
            backup_file.write_text(content)
            
            # Save all directives separately in backup directory
            self.backup_dir.mkdir(exist_ok=True)
            
            for directive_type, lines in directives.items():
                if lines:
                    directive_file = self.backup_dir / f"directives_{directive_type}.txt"
                    directive_file.write_text('\n'.join(lines))
                    
        except FileNotFoundError:
            pass
    
    def restore_all_directives(self) -> int:
        """Restore all manual directives that might have been removed by go mod tidy.
        
        Returns:
            Number of directives restored.
        """
        directive_types = ['go', 'toolchain', 'replace', 'exclude', 'retract', 'comments']
        restored_count = 0
        
        try:
            current_content = self.go_mod_path.read_text()
            
            for directive_type in directive_types:
                directive_file = self.backup_dir / f"directives_{directive_type}.txt"
                if directive_file.exists():
                    directives = directive_file.read_text().strip()
                    
                    if directives:
                        # Check if any directives are missing
                        missing_directives = []
                        for directive in directives.split('\n'):
                            if directive.strip() and directive not in current_content:
                                missing_directives.append(directive)
                        
                        # Add missing directives
                        if missing_directives:
                            with self.go_mod_path.open('a') as f:
                                f.write('\n' + '\n'.join(missing_directives) + '\n')
                            print(f"Restored {len(missing_directives)} {directive_type} directives")
                            restored_count += len(missing_directives)
                            
        except FileNotFoundError:
            pass
        
        if restored_count > 0:
            print(f"🔒 Total restored: {restored_count} directives")
        
        return restored_count
    
    def go_bump(self, 
                module_path: str, 
                new_version: str, 
                preserve_manual_directives: bool = True, 
                backup_go_mod: bool = True) -> None:
        """Upgrade a module to a new version.
        
        Args:
            module_path: Path of module to upgrade.
            new_version: Target version.
            preserve_manual_directives: Whether to preserve manual directives.
            backup_go_mod: Whether to backup go.mod before changes.
        """
        # Backup go.mod before making changes if enabled
        if backup_go_mod:
            self.backup_go_mod_file()
        
        run(["go", "get", f"{module_path}@{new_version}"], check=True)
        run(["go", "mod", "tidy"], check=True)
        
        # Restore any manual directives that were removed if enabled
        if preserve_manual_directives:
            self.restore_all_directives()
