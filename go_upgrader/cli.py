#!/usr/bin/env python3
"""Command-line interface for go-upgrader."""

import argparse
import sys
from pathlib import Path

from .config import Config
from .subprocess_utils import run
from .module_operations import pick_module, get_all_upgradeable_modules
from .file_operations import GoModManager
from .upgrade_strategies import BatchUpgradeStrategy, SequentialUpgradeStrategy, run_test_commands, print_llm_prompt


def print_dry_run_info(modules, strategy, skipped_go_version=None, max_go_version=None):
    """Print what modules would be upgraded in dry-run mode."""
    if not modules and not skipped_go_version:
        print("No upgradeable modules found.")
        return
    
    print(f"=== DRY RUN: {strategy.upper()} UPGRADE STRATEGY ===")
    
    if max_go_version:
        print(f"Maximum Go version constraint: {max_go_version}")
        print()
    
    if skipped_go_version:
        print(f"⚠️  SKIPPED {len(skipped_go_version)} modules (require Go > {max_go_version}):")
        for i, mod in enumerate(skipped_go_version[:10], 1):  # Show first 10
            indirect_marker = " (indirect)" if mod.get("indirect", False) else ""
            print(f"  {i:2d}. {mod['path']}{indirect_marker}")
            print(f"      {mod['current']} → {mod['update']} (requires Go {mod['required_go']})")
        if len(skipped_go_version) > 10:
            print(f"      ... and {len(skipped_go_version) - 10} more")
        print()
    
    if modules:
        print(f"✅ UPGRADEABLE {len(modules)} modules:")
        for i, mod in enumerate(modules, 1):
            indirect_marker = " (indirect)" if mod.get("indirect", False) else ""
            go_version_info = f" (Go {mod['required_go']})" if mod.get("required_go") else ""
            print(f"{i:2d}. {mod['path']}{indirect_marker}{go_version_info}")
            print(f"    {mod['current']} → {mod['update']}")
            print()
    else:
        print("No modules can be upgraded within Go version constraints.")
        return
    
    print(f"Strategy: {strategy}")
    if strategy == "sequential":
        print("Modules would be upgraded one at a time with verification after each.")
    elif strategy == "batch":
        print("All modules would be upgraded at once, then verified.")
    elif strategy == "single":
        print("Only the first module would be upgraded.")
    
    print("\nTo perform the actual upgrade, run without --dry-run")


def main():
    """Main entry point for the go-upgrader CLI."""
    # Load configuration
    config = Config()
    default_policy = config.get_semver_policy()
    test_commands = config.get_test_commands()
    upgrade_strategy = config.get_upgrade_strategy()
    max_go_version = config.get_max_go_version()
    
    # Protection settings - merge config with go.mod comments
    protection = config.get_protection_settings()
    go_mod_manager = GoModManager()
    go_mod_protection = go_mod_manager.read_protection_comments()
    
    # go.mod comments override config settings
    preserve_manual_directives = go_mod_protection.get(
        "preserve_replace_directives", 
        protection.get("preserve_manual_directives", True)
    )
    preserve_comments = go_mod_protection.get(
        "preserve_comments", 
        protection.get("preserve_comments", True)
    )
    backup_go_mod = go_mod_protection.get(
        "backup_go_mod", 
        protection.get("backup_go_mod", True)
    )
    
    if go_mod_protection:
        print(f"🔒 Protection settings from go.mod: {go_mod_protection}")

    # Parse command line arguments
    parser = argparse.ArgumentParser(description="Go module upgrade tool (identify → bump → verify → assist fix).")
    parser.add_argument("--module", help="Exact module path to upgrade (optional).")
    parser.add_argument("--policy", choices=["patch", "minor", "major"], default=default_policy,
                        help=f"Allow patch/minor/major (default from config: {default_policy})")
    parser.add_argument("--strategy", choices=["single", "sequential", "batch"], default=upgrade_strategy,
                        help=f"Upgrade strategy (default from config: {upgrade_strategy})")
    parser.add_argument("--timeout", type=int, default=15*60, help="go test timeout seconds (default: 900).")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be upgraded without making changes.")
    parser.add_argument("--include-indirect", action="store_true", 
                        help="Include indirect dependencies in upgrades (default: only direct dependencies).")
    args = parser.parse_args()

    # Quick sanity check
    if run(["go", "env"], capture=False).returncode != 0:
        print("Error: 'go' toolchain not found in PATH.", file=sys.stderr)
        sys.exit(2)

    # Handle dry-run mode first
    if args.dry_run:
        if args.strategy == "single":
            mod = pick_module(args.module, args.policy)
            modules = [mod] if mod else []
            skipped_go_version = []
        else:
            modules, skipped_go_version = get_all_upgradeable_modules(
                args.policy, max_go_version, args.include_indirect
            )
            if args.module:
                modules = [m for m in modules if m["path"] == args.module]
                skipped_go_version = [m for m in skipped_go_version if m["path"] == args.module]
        
        print_dry_run_info(modules, args.strategy, skipped_go_version, max_go_version)
        sys.exit(0)

    # Handle different upgrade strategies
    if args.strategy == "single":
        # Original single module upgrade behavior
        mod = pick_module(args.module, args.policy)
        if not mod:
            msg = "No upgradeable module found"
            if args.module:
                msg += f" for {args.module}"
            msg += f" under policy '{args.policy}'."
            print(msg)
            sys.exit(0)

        path, cur, new = mod["path"], mod["current"], mod["update"]
        print(f"==> Bumping {path}: {cur} → {new}")
        try:
            go_mod_manager.go_bump(path, new, preserve_manual_directives, backup_go_mod)
        except Exception as e:
            print(f"❌ go get/tidy failed for {path}@{new}: {e}")
            sys.exit(1)

        # Run configured test commands
        print(f"Running test commands: {test_commands}")
        ok, logs = run_test_commands(test_commands, args.timeout)
        if ok:
            print(f"✅ Success: {path} upgraded to {new} and all tests passed.")
            sys.exit(0)

        # Save logs + print LLM prompt
        try:
            with open("upgrade_fail.log", "w", encoding="utf-8") as f:
                f.write(logs)
        except Exception:
            pass
        print(f"❌ Tests failed. Logs saved to upgrade_fail.log.")
        print_llm_prompt(path, cur, new, logs)
        sys.exit(1)

    elif args.strategy == "sequential":
        # Sequential upgrade: one module at a time with verification
        modules, skipped_go_version = get_all_upgradeable_modules(
            args.policy, max_go_version, args.include_indirect
        )
        if not modules:
            if skipped_go_version:
                print(f"No upgradeable modules found under policy '{args.policy}' and Go version constraint '{max_go_version}'.")
                print(f"Skipped {len(skipped_go_version)} modules due to Go version requirements.")
            else:
                print(f"No upgradeable modules found under policy '{args.policy}'.")
            sys.exit(0)

        if args.module:
            # Filter to specific module if requested
            modules = [m for m in modules if m["path"] == args.module]
            if not modules:
                print(f"Module {args.module} not found in upgradeable modules.")
                sys.exit(0)

        print(f"Found {len(modules)} upgradeable modules for sequential upgrade")
        if skipped_go_version:
            print(f"Skipped {len(skipped_go_version)} modules due to Go version constraints")
        
        strategy = SequentialUpgradeStrategy(go_mod_manager)
        successful, failed = strategy.upgrade(
            modules, test_commands, args.timeout, preserve_manual_directives, backup_go_mod
        )
        
        print(f"\n=== Sequential Upgrade Summary ===")
        print(f"✅ Successful: {len(successful)}")
        print(f"❌ Failed: {len(failed)}")
        
        if failed:
            print(f"\nFailed upgrades:")
            for failure in failed:
                mod = failure["module"]
                print(f"  - {mod['path']}: {mod['current']} → {mod['update']}")
                # Save logs for the first failure
                try:
                    with open("upgrade_fail.log", "w", encoding="utf-8") as f:
                        f.write(failure["logs"])
                    print(f"    Logs saved to upgrade_fail.log")
                    print_llm_prompt(mod["path"], mod["current"], mod["update"], failure["logs"])
                    break  # Only show LLM prompt for first failure
                except Exception:
                    pass
        
        if failed:
            sys.exit(1)
        else:
            print("🎉 All modules upgraded successfully!")
            sys.exit(0)

    elif args.strategy == "batch":
        # Batch upgrade: all modules at once, then verify
        modules, skipped_go_version = get_all_upgradeable_modules(
            args.policy, max_go_version, args.include_indirect
        )
        if not modules:
            if skipped_go_version:
                print(f"No upgradeable modules found under policy '{args.policy}' and Go version constraint '{max_go_version}'.")
                print(f"Skipped {len(skipped_go_version)} modules due to Go version requirements.")
            else:
                print(f"No upgradeable modules found under policy '{args.policy}'.")
            sys.exit(0)

        if args.module:
            # Filter to specific module if requested
            modules = [m for m in modules if m["path"] == args.module]
            if not modules:
                print(f"Module {args.module} not found in upgradeable modules.")
                sys.exit(0)

        print(f"Found {len(modules)} upgradeable modules for batch upgrade")
        if skipped_go_version:
            print(f"Skipped {len(skipped_go_version)} modules due to Go version constraints")
        
        strategy = BatchUpgradeStrategy(go_mod_manager)
        successful, failed = strategy.upgrade(
            modules, test_commands, args.timeout, preserve_manual_directives, backup_go_mod
        )
        
        if failed:
            print(f"❌ Batch upgrade failed")
            sys.exit(1)

        # Run test commands after all upgrades
        print(f"Running test commands after batch upgrade: {test_commands}")
        ok, logs = run_test_commands(test_commands, args.timeout)
        if ok:
            print("🎉 All modules upgraded successfully and tests passed!")
            sys.exit(0)

        # Save logs + print LLM prompt
        try:
            with open("upgrade_fail.log", "w", encoding="utf-8") as f:
                f.write(logs)
        except Exception:
            pass
        print(f"❌ Tests failed after batch upgrade. Logs saved to upgrade_fail.log.")
        print_llm_prompt("multiple modules", "various", "various", logs)
        sys.exit(1)


if __name__ == "__main__":
    main()
