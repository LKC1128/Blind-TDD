"""Comprehensive unit tests for parse_version, compare_versions, and satisfies against SPEC.md."""

import pytest
from solution import parse_version, compare_versions, satisfies


# ===================================================================
# 1. parse_version tests
# ===================================================================

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("0.0.0", (0, 0, 0, (), "")),
        ("1.2.3", (1, 2, 3, (), "")),
        ("10.20.30", (10, 20, 30, (), "")),
        ("1.2.3-alpha", (1, 2, 3, ("alpha",), "")),
        ("1.2.3-alpha.1", (1, 2, 3, ("alpha", 1), "")),
        ("1.2.3-1.5.9", (1, 2, 3, (1, 5, 9), "")),
        ("1.2.3+build", (1, 2, 3, (), "build")),
        ("1.2.3+build.1-meta", (1, 2, 3, (), "build.1-meta")),
        ("1.2.3-alpha.1+build.123", (1, 2, 3, ("alpha", 1), "build.123")),
        ("1.0.0-0", (1, 0, 0, (0,), "")),
        ("1.0.0-01a", (1, 0, 0, ("01a",), "")),
        ("1.0.0+01", (1, 0, 0, (), "01")),
    ],
)
def test_parse_version_valid(raw, expected):
    assert parse_version(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "01.2.3",
        "1.02.3",
        "1.2.03",
        "0.0.01",
        "+1.2.3",
        "-1.2.3",
        " 1.2.3",
        "1.2.3 ",
        "v1.2.3",
        "1.2",
        "1",
        "1.2.3-01",
        "1.2.3-00",
        "1.2.3-",
        "1.2.3+",
        "1.2.3-a..b",
        "1.2.3-a.",
        "1.2.3-.b",
        "1.2.3+build+",
        "not-a-version",
        "",
        None,  # type: ignore
    ],
)
def test_parse_version_invalid(raw):
    with pytest.raises((ValueError, TypeError)):
        parse_version(raw)  # type: ignore


# ===================================================================
# 2. compare_versions tests
# ===================================================================

@pytest.mark.parametrize(
    "v1,v2,expected",
    [
        # Numerical precedence (major, minor, patch)
        ("1.0.0", "2.0.0", -1),
        ("2.0.0", "1.9.9", 1),
        ("1.2.3", "1.2.3", 0),
        ("1.2.4", "1.2.3", 1),
        ("1.3.0", "1.2.9", 1),
        
        # Pre-release vs no pre-release
        ("1.0.0-alpha", "1.0.0", -1),
        ("1.0.0", "1.0.0-alpha", 1),
        
        # Both pre-release: int vs int
        ("1.0.0-2", "1.0.0-10", -1),
        ("1.0.0-10", "1.0.0-2", 1),
        ("1.0.0-5", "1.0.0-5", 0),
        
        # Both pre-release: str vs str
        ("1.0.0-alpha", "1.0.0-beta", -1),
        ("1.0.0-beta", "1.0.0-alpha", 1),
        
        # Both pre-release: int vs str (int always lower precedence)
        ("1.0.0-1", "1.0.0-alpha", -1),
        ("1.0.0-alpha", "1.0.0-1", 1),
        
        # Identifiers count tie-breaking
        ("1.0.0-alpha", "1.0.0-alpha.1", -1),
        ("1.0.0-alpha.1", "1.0.0-alpha", 1),
        ("1.0.0-alpha.1", "1.0.0-alpha.beta", -1),
        
        # Build metadata ignored
        ("1.0.0+build1", "1.0.0+build2", 0),
        ("1.0.0-alpha+build1", "1.0.0-alpha+build2", 0),
        ("1.0.0+build1", "1.0.0", 0),
        
        # Complex spec example precedence order
        ("1.0.0-alpha", "1.0.0-alpha.1", -1),
        ("1.0.0-alpha.1", "1.0.0-alpha.beta", -1),
        ("1.0.0-alpha.beta", "1.0.0-beta", -1),
        ("1.0.0-beta", "1.0.0-beta.2", -1),
        ("1.0.0-beta.2", "1.0.0-beta.11", -1),
        ("1.0.0-beta.11", "1.0.0-rc.1", -1),
        ("1.0.0-rc.1", "1.0.0", -1),
    ],
)
def test_compare_versions(v1, v2, expected):
    assert compare_versions(v1, v2) == expected


def test_compare_versions_invalid():
    with pytest.raises((ValueError, TypeError)):
        compare_versions("invalid", "1.0.0")
    with pytest.raises((ValueError, TypeError)):
        compare_versions("1.0.0", "invalid")


# ===================================================================
# 3. satisfies tests
# ===================================================================

@pytest.mark.parametrize(
    "version,range_expr,expected",
    [
        # Exact match
        ("1.2.3", "1.2.3", True),
        ("1.2.3", "=1.2.3", True),
        ("1.2.4", "1.2.3", False),
        ("1.2.4", "=1.2.3", False),
        
        # Comparisons
        ("1.2.3", ">=1.0.0", True),
        ("1.0.0", ">=1.0.0", True),
        ("0.9.9", ">=1.0.0", False),
        ("1.2.3", ">1.2.2", True),
        ("1.2.3", ">1.2.3", False),
        ("1.2.3", "<=1.2.3", True),
        ("1.2.4", "<=1.2.3", False),
        ("1.2.3", "<1.2.4", True),
        ("1.2.4", "<1.2.4", False),
        
        # AND (whitespace-separated) & OR (||)
        ("1.2.3", ">=1.0.0 <2.0.0", True),
        ("2.0.0", ">=1.0.0 <2.0.0", False),
        ("1.2.3", "1.0.0 || 1.2.3 || 2.0.0", True),
        ("1.2.4", "1.0.0 || 1.2.3 || 2.0.0", False),
        ("1.5.0", ">=1.0.0 <1.2.0 || >=1.4.0 <1.6.0", True),
        
        # Caret ranges (^X.Y.Z)
        ("1.2.3", "^1.2.3", True),
        ("1.9.9", "^1.2.3", True),
        ("2.0.0", "^1.2.3", False),
        ("1.2.2", "^1.2.3", False),
        ("2.0.0-alpha", "^1.2.3", False),
        
        ("0.2.3", "^0.2.3", True),
        ("0.2.9", "^0.2.3", True),
        ("0.3.0", "^0.2.3", False),
        ("0.3.0-alpha", "^0.2.3", False),
        ("0.2.2", "^0.2.3", False),
        
        ("0.0.3", "^0.0.3", True),
        ("0.0.4", "^0.0.3", False),
        ("0.0.4-alpha", "^0.0.3", False),
        ("0.0.2", "^0.0.3", False),
        
        # Tilde ranges (~X.Y.Z)
        ("1.2.3", "~1.2.3", True),
        ("1.2.9", "~1.2.3", True),
        ("1.3.0", "~1.2.3", False),
        ("1.2.2", "~1.2.3", False),
        
        # Pre-release matching rule (npm-style SemVer range rule)
        ("1.2.3-alpha.1", ">=1.0.0 <2.0.0", False),
        ("1.2.3-alpha.1", ">=1.2.3-alpha.0 <2.0.0", True),
        ("1.2.4-alpha.1", ">=1.2.3-alpha.0 <2.0.0", False),
        ("1.2.3-alpha.1", "^1.2.3", False),
        ("1.2.3-alpha.1", "^1.2.3-alpha.0", True),
        
        # Build metadata in version/range
        ("1.2.3+build1", ">=1.2.3", True),
        ("1.2.3", ">=1.2.3+build1", True),
    ],
)
def test_satisfies(version, range_expr, expected):
    assert satisfies(version, range_expr) == expected


@pytest.mark.parametrize(
    "range_expr",
    [
        "",
        "   ",
        "||",
        ">=1.0.0 || ",
        " || <2.0.0",
        "invalid-operator",
    ],
)
def test_satisfies_invalid_range_expr(range_expr):
    with pytest.raises(ValueError):
        satisfies("1.2.3", range_expr)


@pytest.mark.parametrize(
    "version",
    [
        "invalid",
        "1.2",
        "",
    ],
)
def test_satisfies_invalid_version(version):
    with pytest.raises(ValueError):
        satisfies(version, ">=1.0.0")
