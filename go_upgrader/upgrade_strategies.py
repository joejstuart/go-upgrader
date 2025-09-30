"""Upgrade strategy implementations for go-upgrader."""

from typing import List, Dict, Any, Tuple
from .subprocess_utils import run
from .file_operations import GoModManager


class UpgradeStrategy:
    """Base class for upgrade strategies."""
    
    def __init__(self, go_mod_manager: GoModManager):
        """Initialize upgrade strategy.
        
        Args:
            go_mod_manager: GoModManager instance for file operations.
        """
        self.go_mod_manager = go_mod_manager
    
    def upgrade(self, 
                modules: List[Dict[str, Any]], 
                test_commands: List[str], 
                timeout_sec: int,
                preserve_manual_directives: bool = True,
                backup_go_mod: bool = True) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Upgrade modules using this strategy.
        
        Args:
            modules: List of modules to upgrade.
            test_commands: Commands to run for verification.
            timeout_sec: Timeout for test commands.
            preserve_manual_directives: Whether to preserve manual directives.
            backup_go_mod: Whether to backup go.mod.
            
        Returns:
            Tuple of (successful_upgrades, failed_upgrades).
        """
        raise NotImplementedError


class BatchUpgradeStrategy(UpgradeStrategy):
    """Batch upgrade strategy - upgrade all modules at once."""
    
    def upgrade(self, 
                modules: List[Dict[str, Any]], 
                test_commands: List[str], 
                timeout_sec: int,
                preserve_manual_directives: bool = True,
                backup_go_mod: bool = True) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Upgrade all modules at once, then verify."""
        print(f"==> Batch upgrading {len(modules)} modules:")
        for module in modules:
            print(f"  {module['path']}: {module['current']} → {module['update']}")
        
        try:
            # Upgrade all modules at once
            for module in modules:
                self.go_mod_manager.go_bump(
                    module["path"], 
                    module["update"], 
                    preserve_manual_directives, 
                    backup_go_mod
                )
            return modules, []
        except Exception as e:
            return [], [{"module": module, "logs": f"Batch upgrade failed: {e}"} for module in modules]


class SequentialUpgradeStrategy(UpgradeStrategy):
    """Sequential upgrade strategy - upgrade one module at a time with verification."""
    
    def upgrade(self, 
                modules: List[Dict[str, Any]], 
                test_commands: List[str], 
                timeout_sec: int,
                preserve_manual_directives: bool = True,
                backup_go_mod: bool = True) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Upgrade modules one at a time, verifying after each. Stops on first failure."""
        successful_upgrades = []
        failed_upgrades = []
        
        for i, module in enumerate(modules, 1):
            print(f"==> Sequential upgrade {i}/{len(modules)}: {module['path']} {module['current']} → {module['update']}")
            
            try:
                self.go_mod_manager.go_bump(
                    module["path"], 
                    module["update"], 
                    preserve_manual_directives, 
                    backup_go_mod
                )
                
                # Verify this single upgrade
                print(f"Running test commands for {module['path']}...")
                ok, logs = self._run_test_commands(test_commands, timeout_sec)
                
                if ok:
                    print(f"✅ {module['path']} upgraded successfully")
                    successful_upgrades.append(module)
                else:
                    print(f"❌ {module['path']} upgrade failed tests")
                    failed_upgrades.append({"module": module, "logs": logs})
                    # Stop on first failure
                    return successful_upgrades, failed_upgrades
                    
            except Exception as e:
                print(f"❌ {module['path']} upgrade failed: {e}")
                failed_upgrades.append({"module": module, "logs": f"go get/tidy failed: {e}"})
                # Stop on first failure
                return successful_upgrades, failed_upgrades
        
        return successful_upgrades, failed_upgrades
    
    def _run_test_commands(self, test_commands: List[str], timeout_sec: int) -> Tuple[bool, str]:
        """Run configured test commands and return success status and logs."""
        all_logs = []
        for cmd in test_commands:
            print(f"Running: {cmd}")
            # Split command into parts for subprocess
            cmd_parts = cmd.split()
            result = run(cmd_parts, timeout=timeout_sec, capture=True)
            all_logs.append(f"=== {cmd} ===\n{result.stdout}\n{result.stderr}\n")
            if result.returncode != 0:
                return False, "".join(all_logs)
        return True, "".join(all_logs)


def run_test_commands(test_commands: List[str], timeout_sec: int) -> Tuple[bool, str]:
    """Run configured test commands and return success status and logs.
    
    Args:
        test_commands: List of commands to run.
        timeout_sec: Timeout for each command.
        
    Returns:
        Tuple of (success, logs).
    """
    all_logs = []
    for cmd in test_commands:
        print(f"Running: {cmd}")
        # Split command into parts for subprocess
        cmd_parts = cmd.split()
        result = run(cmd_parts, timeout=timeout_sec, capture=True)
        all_logs.append(f"=== {cmd} ===\n{result.stdout}\n{result.stderr}\n")
        if result.returncode != 0:
            return False, "".join(all_logs)
    return True, "".join(all_logs)


def print_llm_prompt(module_path: str, current_version: str, new_version: str, logs: str) -> None:
    """Print LLM prompt for fixing upgrade issues.
    
    Args:
        module_path: Path of the module that was upgraded.
        current_version: Previous version.
        new_version: New version.
        logs: Error logs from failed tests.
    """
    truncated = logs if len(logs) <= 3000 else logs[:3000] + "\n... (truncated)"
    prompt = f"""
--- Copy below into your fixer LLM ---
You are a senior Go maintainer. Fix compile/test failures caused by upgrading a single dependency.

CONTEXT:
- Module upgraded: {module_path} {current_version} -> {new_version}
- This is a Go module upgrade that has caused test/compile failures
- You need to fix the code to work with the new version

RULES:
- Make MINIMAL changes - only fix what's broken
- Change code ONLY in packages/files shown in the error messages
- You MAY edit go.mod if needed (replace directives, exclusions, etc.) - the protection system will preserve your changes
- Add comments to go.mod changes explaining why they're needed (e.g., "// LLM_UPGRADER_PROTECTION: preserve_replace_directives")
- Do NOT edit go.sum files directly (let 'go mod tidy' handle it)
- Do NOT pin transitive dependencies unless absolutely necessary
- If types moved across major versions, update imports conservatively only where errors occur
- Preserve existing code style and patterns
- If a function signature changed, update all callers consistently
- For compatibility issues, consider using replace directives in go.mod as a temporary solution

OUTPUT FORMAT:
- Fix the code directly by making the necessary changes
- Explain what you changed and why
- Show the specific files and lines you modified
- Ensure the fix resolves the compile/test failures

ERROR LOGS:
{truncated}

--- End ---
""".strip("\n")
    print(prompt)
