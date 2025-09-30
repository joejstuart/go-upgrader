"""Version utility functions for go-upgrader."""

import re
from typing import Tuple, Optional


def semver_tuple(version: Optional[str]) -> Tuple[int, int, int]:
    """Parse semantic version into tuple.
    
    Args:
        version: Version string like "v1.2.3-rc.1".
        
    Returns:
        Tuple of (major, minor, patch) or (0, 0, 0) if invalid.
    """
    if not version:
        return (0, 0, 0)
    
    match = re.match(r"v?(\d+)\.(\d+)\.(\d+)", version)
    if not match:
        return (0, 0, 0)
    
    return tuple(int(x) for x in match.groups())


def policy_allows(old_version: str, new_version: str, policy: str) -> bool:
    """Check if upgrade policy allows the version change.
    
    Args:
        old_version: Current version.
        new_version: Target version.
        policy: Policy type ('any', 'patch', 'minor', 'major').
        
    Returns:
        True if policy allows the upgrade.
    """
    if policy == "any":
        return True
    
    old_major, old_minor, old_patch = semver_tuple(old_version)
    new_major, new_minor, new_patch = semver_tuple(new_version)
    
    if policy == "patch":
        return (new_major, new_minor) == (old_major, old_minor) and new_patch > old_patch
    
    if policy == "minor":
        same_major = new_major == old_major
        higher_minor = new_minor > old_minor or (
            (new_minor, new_patch) > (old_minor, old_patch) and new_minor == old_minor
        )
        return same_major and higher_minor
    
    return False


def parse_go_version(version_str: Optional[str]) -> Tuple[int, int, int]:
    """Parse Go version string into tuple.
    
    Args:
        version_str: Go version string like '1.24.6'.
        
    Returns:
        Tuple of (major, minor, patch) or (0, 0, 0) if invalid.
    """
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


def compare_go_versions(version1: str, version2: str) -> int:
    """Compare two Go versions.
    
    Args:
        version1: First version to compare.
        version2: Second version to compare.
        
    Returns:
        -1 if v1 < v2, 0 if equal, 1 if v1 > v2.
    """
    v1 = parse_go_version(version1)
    v2 = parse_go_version(version2)
    
    if v1 < v2:
        return -1
    elif v1 > v2:
        return 1
    else:
        return 0
