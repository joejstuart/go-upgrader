"""Module operation functions for go-upgrader."""

import json
from typing import List, Dict, Any, Optional, Tuple, Iterator
from .subprocess_utils import run
from .version import policy_allows, parse_go_version, compare_go_versions


def stream_go_list_updates() -> Iterator[Dict[str, Any]]:
    """Parse concatenated JSON objects from `go list -m -u -json all`.
    
    Yields:
        Dictionary containing module information.
    """
    result = run(["go", "list", "-m", "-u", "-json", "all"], capture=True, check=True)
    content = result.stdout.lstrip()
    decoder = json.JSONDecoder()
    idx = 0
    
    while idx < len(content):
        obj, end = decoder.raw_decode(content, idx)
        yield obj
        # Skip whitespace between objects
        while end < len(content) and content[end].isspace():
            end += 1
        idx = end


def pick_module(target: Optional[str], policy: str) -> Optional[Dict[str, Any]]:
    """Pick a single module for upgrade.
    
    Args:
        target: Specific module path to target, or None for any.
        policy: Upgrade policy to apply.
        
    Returns:
        Module information dict or None if no suitable module found.
    """
    for module in stream_go_list_updates():
        update = (module.get("Update") or {}).get("Version")
        if not update:
            continue
        
        if target and module.get("Path") != target:
            continue
        
        if not target and module.get("Indirect", False):
            # Prefer direct dependencies by default
            continue
        
        current = module.get("Version") or ""
        if not policy_allows(current, update, policy):
            continue
        
        return {
            "path": module["Path"],
            "current": current,
            "update": update,
            "indirect": module.get("Indirect", False)
        }
    
    return None


def get_module_go_version(module_path: str, version: str) -> Optional[str]:
    """Get the Go version required by a specific module version.
    
    Args:
        module_path: Module path.
        version: Module version.
        
    Returns:
        Required Go version or None if not available.
    """
    try:
        cmd = ["go", "list", "-m", "-f", "{{.GoVersion}}", f"{module_path}@{version}"]
        result = run(cmd, capture=True, check=True)
        go_version = result.stdout.strip()
        return go_version if go_version and go_version != "go1.0" else None
    except Exception:
        return None


def get_all_upgradeable_modules(
    policy: str, 
    max_go_version: Optional[str] = None, 
    include_indirect: bool = False
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Get all modules that can be upgraded according to policy and constraints.
    
    Args:
        policy: Upgrade policy to apply.
        max_go_version: Maximum Go version constraint.
        include_indirect: Whether to include indirect dependencies.
        
    Returns:
        Tuple of (upgradeable_modules, skipped_modules).
    """
    modules = []
    skipped_go_version = []
    
    for module in stream_go_list_updates():
        update = (module.get("Update") or {}).get("Version")
        if not update:
            continue
        
        current = module.get("Version") or ""
        if not policy_allows(current, update, policy):
            continue
        
        # Skip indirect dependencies unless explicitly requested
        if module.get("Indirect", False) and not include_indirect:
            continue
        
        # Check Go version requirement if max_go_version is specified
        if max_go_version:
            required_go_version = get_module_go_version(module["Path"], update)
            if required_go_version:
                if compare_go_versions(required_go_version, max_go_version) > 0:
                    skipped_go_version.append({
                        "path": module["Path"],
                        "current": current,
                        "update": update,
                        "required_go": required_go_version,
                        "max_go": max_go_version,
                        "indirect": module.get("Indirect", False)
                    })
                    continue
        
        modules.append({
            "path": module["Path"],
            "current": current,
            "update": update,
            "indirect": module.get("Indirect", False),
            "required_go": get_module_go_version(module["Path"], update) if max_go_version else None
        })
    
    return modules, skipped_go_version
