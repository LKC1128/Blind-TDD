"""Comprehensive unit tests for SemVer 2.0.0 parser, comparator, and range matcher (SPEC.md)."""

from __future__ import annotations

import pytest

from solution import parse_version, compare_versions, satisfies


# ============================================================================
# Tests for parse_version
# ============================================================================

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("0.0.0", (0, 0, 0, (), "")),
        ("1.2.3", (1, 2, 3, (), "")),
        ("10.20.30", (10, 20, 30, (), "")),
        ("1.2.3-alpha", (1, 2, 3, ("alpha",), "")),
        ("1.2.3-alpha.1", (1, 2, 3, ("alpha", 1), "")),
        ("1.2.3-0.3.7", (1, 2, 3, (0, 3, 7), "")),
        ("1.2.3-x.7.z.92", (1, 2, 3, ("x", 7, "z", 92), "")),
        ("1.2.3-01a", (1, 2, 3, ("01a",), "")),  # alphanumeric allows leading zeros
        ("1.2.3+build", (1, 2, 3, (), "build")),
        ("1.2.3+build.1-rc.1", (1, 2, 3, (), "build.1-rc.1")),
        ("1.2.3-alpha+build", (1, 2, 3, ("alpha",), "build")),
        ("1.2.3-alpha.1+build.123", (1, 2, 3, ("alpha", 1), "build.123")),
        ("1.2.3-0", (1, 2, 3, (0,), "")),
        ("1.2.3-0.0", (1, 2, 3, (0, 0), "")),
    ],
)
def test_parse_version_valid(raw: str, expected: tuple):
    assert parse_version(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "1",
        "1.2",
        "1.2.3.4",
        "01.2.3",  # leading zero in major
        "1.02.3",  # leading zero in minor
        "1.2.03",  # leading zero in patch
        "+1.2.3",
        "-1.2.3",
        "1.2.3-01",  # numeric-only with leading zero in pre-release
        "1.2.3-1.01",
        "1.2.3-",  # empty pre-release identifier
        "1.2.3-alpha..1",  # empty identifier between dots
        "1.2.3+",  # empty build
        "1.2.3+build..1",  # empty build identifier
        "v1.2.3",  # leading v not allowed
        "1.2.3 ",  # trailing space
        " 1.2.3",  # leading space
        "1.2.3-alpha bar",
    ],
)
def test_parse_version_invalid(raw: str):
    with pytest.raises((ValueError, TypeError)):
        parse_version(raw) # type: ignore


# ============================================================================
# Tests for compare_versions
# ============================================================================

@pytest.mark.parametrize(
    "v1,v2,expected",
    [
        # Basic major.minor.patch precedence
        ("1.0.0", "2.0.0", -1),
        ("2.0.0", "1.0.0", 1),
        ("1.0.0", "1.0.0", 0),
        ("1.2.3", "1.2.4", -1),
        ("1.3.0", "1.2.9", 1),
        
        # Pre-release vs no pre-release
        ("1.0.0-alpha", "1.0.0", -1),
        ("1.0.0", "1.0.0-alpha", 1),
        
        # Pre-release comparisons
        ("1.0.0-alpha", "1.0.0-alpha.1", -1),
        ("1.0.0-alpha.1", "1.0.0-alpha.beta", -1),
        ("1.0.0-alpha.beta", "1.0.0-beta", -1),
        ("1.0.0-beta", "1.0.0-beta.2", -1),
        ("1.0.0-beta.2", "1.0.0-beta.11", -1),
        ("1.0.0-beta.11", "1.0.0-rc.1", -1),
        ("1.0.0-rc.1", "1.0.0", -1),
        
        # Numeric vs non-numeric pre-release identifiers (numeric ALWAYS lower)
        ("1.0.0-2", "1.0.0-10", -1),
        ("1.0.0-1", "1.0.0-alpha", -1),
        ("1.0.0-alpha", "1.0.0-1", 1),
        ("1.0.0-0", "1.0.0-a", -1),
        
        # More identifiers vs fewer identifiers
        ("1.0.0-alpha", "1.0.0-alpha.1", -1),
        ("1.0.0-alpha.1", "1.0.0-alpha", 1),
        ("1.0.0-alpha.1", "1.0.0-alpha.1.space", -1),
        
        # Build metadata ignored
        ("1.0.0+build1", "1.0.0+build2", 0),
        ("1.0.0-alpha+build1", "1.0.0-alpha+build2", 0),
        ("1.0.0+build1", "1.0.0", 0),
    ],
)
def test_compare_versions(v1: str, v2: str, expected: int):
    assert compare_versions(v1, v2) == expected


def test_compare_versions_invalid():
    with pytest.raises(ValueError):
        compare_versions("invalid", "1.0.0")
    with pytest.raises(ValueError):
        compare_versions("1.0.0", "invalid")


# ============================================================================
# Tests for satisfies
# ============================================================================

@pytest.mark.parametrize(
    "version,range_expr,expected",
    [
        # Exact / basic
        ("1.2.3", "1.2.3", True),
        ("1.2.3", "=1.2.3", True),
        ("1.2.4", "1.2.3", False),
        ("1.2.3", ">=1.2.3", True),
        ("1.2.3", ">1.2.2", True),
        ("1.2.3", "<=1.2.3", True),
        ("1.2.3", "<1.2.4", True),
        ("1.2.3", ">1.2.3", False),
        ("1.2.3", "<1.2.3", False),
        
        # AND / OR ranges
        ("1.5.0", ">=1.0.0 <2.0.0", True),
        ("2.5.0", ">=1.0.0 <2.0.0", False),
        ("1.5.0", "<1.0.0 || >=2.0.0", False),
        ("0.5.0", "<1.0.0 || >=2.0.0", True),
        
        # Caret ranges (^X.Y.Z)
        ("1.2.3", "^1.2.3", True),
        ("1.9.9", "^1.2.3", True),
        ("2.0.0", "^1.2.3", False),
        ("0.2.3", "^0.2.3", True),
        ("0.2.4", "^0.2.3", True),
        ("0.3.0", "^0.2.3", False),
        ("0.0.3", "^0.0.3", True),
        ("0.0.4", "^0.0.3", False),
        
        # Tilde ranges (~X.Y.Z)
        ("1.2.3", "~1.2.3", True),
        ("1.2.5", "~1.2.3", True),
        ("1.3.0", "~1.2.3", False),
        ("0.2.3", "~0.2.3", True),
        ("0.2.4", "~0.2.3", True),
        ("0.3.0", "~0.2.3", False),
        
        # Pre-release matching rule (npm-style)
        ("1.2.3-alpha.1", ">=1.0.0 <2.0.0", False),
        ("1.2.3-alpha.1", ">=1.2.3-alpha.0 <2.0.0", True),
        ("1.2.4-alpha.1", ">=1.2.3-alpha.0 <2.0.0", False),
        ("1.2.3-alpha.1", "1.2.3-alpha.1", True),
        ("1.2.3-alpha.1", "^1.2.3-alpha.0", True),
        ("1.2.3-beta.1", "^1.2.3-alpha.0", True),
        ("1.2.4-alpha.1", "^1.2.3-alpha.0", False),
    ],
)
def test_satisfies_cases(version: str, range_expr: str, expected: bool):
    assert satisfies(version, range_expr) == expected


@pytest.mark.parametrize(
    "version,range_expr",
    [
        ("", ">=1.0.0"),
        ("1.2.3", ""),
        ("1.2.3", "||"),
        ("1.2.3", ">=1.0.0 || "),
        ("invalid", ">=1.0.0"),
        ("1.2.3", "invalid-op"),
        ("1.2.3", ">=invalid"),
    ],
)
def test_satisfies_invalid(version: str, range_expr: str):
    with pytest.raises(ValueError):
        satisfies(version, range_expr)
