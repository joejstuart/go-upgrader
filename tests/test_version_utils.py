"""Tests for version utility functions."""

import pytest
import sys
from pathlib import Path

# Import the functions we want to test
sys.path.insert(0, str(Path(__file__).parent.parent))
from go_upgrader.version import semver_tuple, policy_allows, parse_go_version, compare_go_versions


class TestSemverTuple:
    """Test semver tuple parsing."""

    def test_semver_tuple_valid(self):
        """Test parsing valid semantic versions."""
        assert semver_tuple("v1.2.3") == (1, 2, 3)
        assert semver_tuple("1.2.3") == (1, 2, 3)
        assert semver_tuple("v1.2.3-rc.1") == (1, 2, 3)
        assert semver_tuple("v10.20.30") == (10, 20, 30)

    def test_semver_tuple_invalid(self):
        """Test parsing invalid semantic versions."""
        assert semver_tuple("invalid") == (0, 0, 0)
        assert semver_tuple("") == (0, 0, 0)
        assert semver_tuple(None) == (0, 0, 0)
        assert semver_tuple("1.2") == (0, 0, 0)


class TestPolicyAllows:
    """Test policy checking functionality."""

    def test_policy_any(self):
        """Test 'any' policy allows all upgrades."""
        assert policy_allows("v1.0.0", "v2.0.0", "any") is True
        assert policy_allows("v1.0.0", "v1.0.1", "any") is True

    def test_policy_patch(self):
        """Test 'patch' policy only allows patch upgrades."""
        # Patch upgrades should be allowed
        assert policy_allows("v1.0.0", "v1.0.1", "patch") is True
        assert policy_allows("v1.0.0", "v1.0.5", "patch") is True
        
        # Minor and major upgrades should not be allowed
        assert policy_allows("v1.0.0", "v1.1.0", "patch") is False
        assert policy_allows("v1.0.0", "v2.0.0", "patch") is False

    def test_policy_minor(self):
        """Test 'minor' policy allows minor and patch upgrades."""
        # Minor upgrades should be allowed
        assert policy_allows("v1.0.0", "v1.1.0", "minor") is True
        assert policy_allows("v1.0.0", "v1.5.0", "minor") is True
        
        # Patch upgrades should be allowed
        assert policy_allows("v1.0.0", "v1.0.1", "minor") is True
        
        # Major upgrades should not be allowed
        assert policy_allows("v1.0.0", "v2.0.0", "minor") is False

    def test_policy_major(self):
        """Test 'major' policy (should not allow anything by default)."""
        assert policy_allows("v1.0.0", "v1.0.1", "major") is False
        assert policy_allows("v1.0.0", "v1.1.0", "major") is False
        assert policy_allows("v1.0.0", "v2.0.0", "major") is False


class TestParseGoVersion:
    """Test Go version parsing."""

    def test_parse_go_version_valid(self):
        """Test parsing valid Go versions."""
        assert parse_go_version("1.21.0") == (1, 21, 0)
        assert parse_go_version("1.24.6") == (1, 24, 6)
        assert parse_go_version("go1.21.0") == (1, 21, 0)
        assert parse_go_version("1.21") == (1, 21, 0)

    def test_parse_go_version_invalid(self):
        """Test parsing invalid Go versions."""
        assert parse_go_version("") == (0, 0, 0)
        assert parse_go_version(None) == (0, 0, 0)
        assert parse_go_version("invalid") == (0, 0, 0)
        assert parse_go_version("1") == (0, 0, 0)


class TestCompareGoVersions:
    """Test Go version comparison."""

    def test_compare_go_versions_equal(self):
        """Test comparing equal versions."""
        assert compare_go_versions("1.21.0", "1.21.0") == 0
        assert compare_go_versions("go1.21.0", "1.21.0") == 0

    def test_compare_go_versions_less_than(self):
        """Test comparing versions where first is less than second."""
        assert compare_go_versions("1.20.0", "1.21.0") == -1
        assert compare_go_versions("1.21.0", "1.21.1") == -1
        assert compare_go_versions("1.21.0", "1.22.0") == -1

    def test_compare_go_versions_greater_than(self):
        """Test comparing versions where first is greater than second."""
        assert compare_go_versions("1.22.0", "1.21.0") == 1
        assert compare_go_versions("1.21.1", "1.21.0") == 1
        assert compare_go_versions("1.22.0", "1.21.0") == 1