#!/usr/bin/env python3
# Copyright The Conforma Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# SPDX-License-Identifier: Apache-2.0

import argparse
import json
import os
import re
import subprocess
import sys
import time

ENV = {**os.environ, "GOWORK": "off", "CGO_ENABLED": "0"}
LOG_PATH = "upgrade_fail.log"

import yaml

def load_config():
    try:
        with open("upgradebot.yaml") as f:
            cfg = yaml.safe_load(f) or {}
    except FileNotFoundError:
        return {}
    return cfg

def run(cmd, timeout=None, capture=False, check=False):
    kwargs = {"env": ENV}
    if capture:
        kwargs["capture_output"] = True
        kwargs["text"] = True
    if timeout:
        kwargs["timeout"] = timeout
    p = subprocess.run(cmd, **kwargs)
    if check and p.returncode != 0:
        if capture:
            sys.stderr.write(p.stdout + p.stderr)
        raise subprocess.CalledProcessError(p.returncode, cmd)
    return p

def stream_go_list_updates():
    """Parse concatenated JSON objects from `go list -m -u -json all`."""
    p = run(["go", "list", "-m", "-u", "-json", "all"], capture=True, check=True)
    s = p.stdout.lstrip()
    dec = json.JSONDecoder()
    idx = 0
    while idx < len(s):
        obj, end = dec.raw_decode(s, idx)
        yield obj
        # skip whitespace between objects
        while end < len(s) and s[end].isspace():
            end += 1
        idx = end

def semver_tuple(v):
    # accepts v like "v1.2.3-rc.1" → (1,2,3) ignoring pre-release
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", v or "")
    if not m:
        return (0, 0, 0)
    return tuple(int(x) for x in m.groups())

def policy_allows(old, new, policy):
    if policy == "any":
        return True
    oM, om, op = semver_tuple(old)
    nM, nm, np = semver_tuple(new)
    if policy == "patch":
        return (nM, nm) == (oM, om) and np > op
    if policy == "minor":
        same_major = nM == oM
        higher_minor = nm > om or ((nm, np) > (om, op) and nm == om)
        return same_major and higher_minor
    return False

def pick_module(target, policy):
    chosen = None
    for m in stream_go_list_updates():
        # Expect fields: Path, Version, Indirect, Update{Version}
        upd = (m.get("Update") or {}).get("Version")
        if not upd:
            continue
        if target and m.get("Path") != target:
            continue
        if not target and m.get("Indirect", False):
            # prefer direct deps by default
            continue
        cur = m.get("Version") or ""
        if not policy_allows(cur, upd, policy):
            continue
        chosen = {"path": m["Path"], "current": cur, "update": upd, "indirect": m.get("Indirect", False)}
        break
    return chosen

def parse_go_version(version_str):
    """Parse Go version string like '1.24.6' into tuple (1, 24, 6)."""
    if not version_str:
        return (0, 0, 0)
    try:
        # Remove 'go' prefix if present
        version_str = version_str.replace('go', '')
        parts = version_str.split('.')
        if len(parts) >= 2:
            major = int(parts[0])
            minor = int(parts[1])
            patch = int(parts[2]) if len(parts) > 2 else 0
            return (major, minor, patch)
    except (ValueError, IndexError):
        pass
    return (0, 0, 0)

def compare_go_versions(version1, version2):
    """Compare two Go versions. Returns -1 if v1 < v2, 0 if equal, 1 if v1 > v2."""
    v1 = parse_go_version(version1)
    v2 = parse_go_version(version2)
    if v1 < v2:
        return -1
    elif v1 > v2:
        return 1
    else:
        return 0

def get_module_go_version(module_path, version):
    """Get the Go version required by a specific module version."""
    try:
        # Use go list to get module info including Go version requirement
        cmd = ["go", "list", "-m", "-f", "{{.GoVersion}}", f"{module_path}@{version}"]
        p = run(cmd, capture=True, check=True)
        go_version = p.stdout.strip()
        return go_version if go_version and go_version != "go1.0" else None
    except subprocess.CalledProcessError:
        return None

def get_all_upgradeable_modules(policy, max_go_version=None, include_indirect=False):
    """Get all modules that can be upgraded according to the policy and Go version constraints."""
    modules = []
    skipped_go_version = []
    
    for m in stream_go_list_updates():
        upd = (m.get("Update") or {}).get("Version")
        if not upd:
            continue
        cur = m.get("Version") or ""
        if not policy_allows(cur, upd, policy):
            continue
        
        # Skip indirect dependencies unless explicitly requested
        if m.get("Indirect", False) and not include_indirect:
            continue
        
        # Check Go version requirement if max_go_version is specified
        if max_go_version:
            required_go_version = get_module_go_version(m["Path"], upd)
            if required_go_version:
                if compare_go_versions(required_go_version, max_go_version) > 0:
                    skipped_go_version.append({
                        "path": m["Path"],
                        "current": cur,
                        "update": upd,
                        "required_go": required_go_version,
                        "max_go": max_go_version,
                        "indirect": m.get("Indirect", False)
                    })
                    continue
        
        modules.append({
            "path": m["Path"], 
            "current": cur, 
            "update": upd, 
            "indirect": m.get("Indirect", False),
            "required_go": get_module_go_version(m["Path"], upd) if max_go_version else None
        })
    
    return modules, skipped_go_version

def go_bump(mod_path, new_version, preserve_manual_directives=True, backup_go_mod=True):
    # Backup go.mod before making changes if enabled
    if backup_go_mod:
        backup_go_mod_file()
    
    run(["go", "get", f"{mod_path}@{new_version}"], check=True)
    run(["go", "mod", "tidy"], check=True)
    
    # Restore any manual directives that were removed if enabled
    if preserve_manual_directives:
        restore_all_directives()

def read_protection_comments():
    """Read protection comments from go.mod file."""
    try:
        with open("go.mod", "r") as f:
            content = f.read()
        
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

def backup_go_mod_file():
    """Backup go.mod and extract all manual directives for restoration."""
    try:
        with open("go.mod", "r") as f:
            content = f.read()
        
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
        with open("go.mod.backup", "w") as f:
            f.write(content)
        
        # Save all directives separately in a backup directory with non-Go extension
        import os
        backup_dir = "go-mod-backup"
        os.makedirs(backup_dir, exist_ok=True)
        
        for directive_type, lines in directives.items():
            if lines:
                with open(f"{backup_dir}/directives_{directive_type}.txt", "w") as f:
                    f.write('\n'.join(lines))
            
    except FileNotFoundError:
        pass

def restore_all_directives():
    """Restore all manual directives that might have been removed by go mod tidy."""
    directive_types = ['go', 'toolchain', 'replace', 'exclude', 'retract', 'comments']
    restored_count = 0
    
    try:
        # Read current go.mod
        with open("go.mod", "r") as f:
            current_content = f.read()
        
        for directive_type in directive_types:
            try:
                # Read backed up directives from backup directory
                with open(f"go-mod-backup/directives_{directive_type}.txt", "r") as f:
                    directives = f.read().strip()
                
                if directives:
                    # Check if any directives are missing
                    missing_directives = []
                    for directive in directives.split('\n'):
                        if directive.strip() and directive not in current_content:
                            missing_directives.append(directive)
                    
                    # Add missing directives
                    if missing_directives:
                        with open("go.mod", "a") as f:
                            f.write('\n' + '\n'.join(missing_directives) + '\n')
                        print(f"Restored {len(missing_directives)} {directive_type} directives")
                        restored_count += len(missing_directives)
                        
            except FileNotFoundError:
                # No backup file for this directive type
                pass
                
        if restored_count > 0:
            print(f"🔒 Total restored: {restored_count} directives")
                
    except FileNotFoundError:
        pass

def restore_replace_directives():
    """Legacy function - now calls restore_all_directives."""
    restore_all_directives()

def upgrade_all_modules_batch(modules, preserve_manual_directives=True, backup_go_mod=True):
    """Upgrade all modules at once, then verify."""
    print(f"==> Batch upgrading {len(modules)} modules:")
    for mod in modules:
        print(f"  {mod['path']}: {mod['current']} → {mod['update']}")
    
    try:
        # Upgrade all modules at once
        for mod in modules:
            go_bump(mod["path"], mod["update"], preserve_manual_directives, backup_go_mod)
        return True, "All modules upgraded successfully"
    except subprocess.CalledProcessError as e:
        return False, f"Batch upgrade failed (exit {e.returncode})"

def upgrade_all_modules_sequential(modules, test_commands, timeout_sec, preserve_manual_directives=True, backup_go_mod=True):
    """Upgrade modules one at a time, verifying after each. Stops on first failure."""
    successful_upgrades = []
    failed_upgrades = []
    
    for i, mod in enumerate(modules, 1):
        print(f"==> Sequential upgrade {i}/{len(modules)}: {mod['path']} {mod['current']} → {mod['update']}")
        
        try:
            go_bump(mod["path"], mod["update"], preserve_manual_directives, backup_go_mod)
            
            # Verify this single upgrade
            print(f"Running test commands for {mod['path']}...")
            ok, logs = run_test_commands(test_commands, timeout_sec)
            
            if ok:
                print(f"✅ {mod['path']} upgraded successfully")
                successful_upgrades.append(mod)
            else:
                print(f"❌ {mod['path']} upgrade failed tests")
                failed_upgrades.append({"module": mod, "logs": logs})
                # Stop on first failure and show LLM prompt
                return successful_upgrades, failed_upgrades
                
        except subprocess.CalledProcessError as e:
            print(f"❌ {mod['path']} upgrade failed (exit {e.returncode})")
            failed_upgrades.append({"module": mod, "logs": f"go get/tidy failed: {e}"})
            # Stop on first failure
            return successful_upgrades, failed_upgrades
    
    return successful_upgrades, failed_upgrades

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

def run_test_commands(test_commands, timeout_sec):
    """Run configured test commands and return success status and logs."""
    all_logs = []
    for cmd in test_commands:
        print(f"Running: {cmd}")
        # Split command into parts for subprocess
        cmd_parts = cmd.split()
        p = run(cmd_parts, timeout=timeout_sec, capture=True)
        all_logs.append(f"=== {cmd} ===\n{p.stdout}\n{p.stderr}\n")
        if p.returncode != 0:
            return False, "".join(all_logs)
    return True, "".join(all_logs)

def print_llm_prompt(mod_path, cur, new, logs):
    truncated = logs if len(logs) <= 3000 else logs[:3000] + "\n... (truncated)"
    prompt = f"""
--- Copy below into your fixer LLM ---
You are a senior Go maintainer. Fix compile/test failures caused by upgrading a single dependency.

CONTEXT:
- Module upgraded: {mod_path} {cur} -> {new}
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

def main():
    cfg = load_config()
    default_policy = cfg.get("semver_policy", "minor")
    test_commands = cfg.get("test_commands", ["go", "test", "./..."])
    upgrade_strategy = cfg.get("upgrade_strategy", "single")
    max_go_version = cfg.get("max_go_version")
    
    # Protection settings - merge config with go.mod comments
    protection = cfg.get("protection", {})
    go_mod_protection = read_protection_comments()
    
    # go.mod comments override config settings
    preserve_manual_directives = go_mod_protection.get("preserve_manual_directives", protection.get("preserve_manual_directives", True))
    preserve_comments = go_mod_protection.get("preserve_comments", protection.get("preserve_comments", True))
    backup_go_mod = go_mod_protection.get("backup_go_mod", protection.get("backup_go_mod", True))
    
    if go_mod_protection:
        print(f"🔒 Protection settings from go.mod: {go_mod_protection}")

    ap = argparse.ArgumentParser(description="Go module upgrade tool (identify → bump → verify → assist fix).")
    ap.add_argument("--module", help="Exact module path to upgrade (optional).")
    ap.add_argument("--policy", choices=["patch", "minor", "major"], default=default_policy,
                    help=f"Allow patch/minor/major (default from config: {default_policy})")
    ap.add_argument("--strategy", choices=["single", "sequential", "batch"], default=upgrade_strategy,
                    help=f"Upgrade strategy (default from config: {upgrade_strategy})")
    ap.add_argument("--timeout", type=int, default=15*60, help="go test timeout seconds (default: 900).")
    ap.add_argument("--dry-run", action="store_true", help="Show what would be upgraded without making changes.")
    ap.add_argument("--include-indirect", action="store_true", 
                    help="Include indirect dependencies in upgrades (default: only direct dependencies).")
    args = ap.parse_args()

    # quick sanity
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
            modules, skipped_go_version = get_all_upgradeable_modules(args.policy, max_go_version, args.include_indirect)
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
            go_bump(path, new, preserve_manual_directives, backup_go_mod)
        except subprocess.CalledProcessError as e:
            print(f"❌ go get/tidy failed for {path}@{new} (exit {e.returncode})")
            sys.exit(e.returncode)

        # Run configured test commands
        print(f"Running test commands: {test_commands}")
        ok, logs = run_test_commands(test_commands, args.timeout)
        if ok:
            print(f"✅ Success: {path} upgraded to {new} and all tests passed.")
            sys.exit(0)

        # Save logs + print LLM prompt
        try:
            with open(LOG_PATH, "w", encoding="utf-8") as f:
                f.write(logs)
        except Exception:
            pass
        print(f"❌ Tests failed. Logs saved to {LOG_PATH}.")
        print_llm_prompt(path, cur, new, logs)
        sys.exit(1)

    elif args.strategy == "sequential":
        # Sequential upgrade: one module at a time with verification
        modules, skipped_go_version = get_all_upgradeable_modules(args.policy, max_go_version, args.include_indirect)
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
        successful, failed = upgrade_all_modules_sequential(modules, test_commands, args.timeout, preserve_manual_directives, backup_go_mod)
        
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
                    with open(LOG_PATH, "w", encoding="utf-8") as f:
                        f.write(failure["logs"])
                    print(f"    Logs saved to {LOG_PATH}")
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
        modules, skipped_go_version = get_all_upgradeable_modules(args.policy, max_go_version, args.include_indirect)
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
        success, message = upgrade_all_modules_batch(modules, preserve_manual_directives, backup_go_mod)
        
        if not success:
            print(f"❌ {message}")
            sys.exit(1)

        # Run test commands after all upgrades
        print(f"Running test commands after batch upgrade: {test_commands}")
        ok, logs = run_test_commands(test_commands, args.timeout)
        if ok:
            print("🎉 All modules upgraded successfully and tests passed!")
            sys.exit(0)

        # Save logs + print LLM prompt
        try:
            with open(LOG_PATH, "w", encoding="utf-8") as f:
                f.write(logs)
        except Exception:
            pass
        print(f"❌ Tests failed after batch upgrade. Logs saved to {LOG_PATH}.")
        print_llm_prompt("multiple modules", "various", "various", logs)
        sys.exit(1)

if __name__ == "__main__":
    main()
