import pytest
from solution import parse_version, compare_versions, satisfies


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("0.0.0", (0, 0, 0, (), "")),
        ("1.2.3", (1, 2, 3, (), "")),
        ("1.2.3-alpha", (1, 2, 3, ("alpha",), "")),
        ("1.2.3-alpha.1", (1, 2, 3, ("alpha", 1), "")),
        ("1.2.3-0", (1, 2, 3, (0,), "")),
        ("1.2.3-10", (1, 2, 3, (10,), "")),
        ("1.2.3+build", (1, 2, 3, (), "build")),
        ("1.2.3-alpha.1+build.123-abc", (1, 2, 3, ("alpha", 1), "build.123-abc")),
        ("1.2.3-01a", (1, 2, 3, ("01a",), "")),
    ],
)
def test_parse_version_valid(raw, expected):
    assert parse_version(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "v1.2.3",
        "1.2",
        "1",
        "01.2.3",
        "1.02.3",
        "1.2.03",
        "+1.2.3",
        "1.-2.3",
        "1.2.3-",
        "1.2.3+",
        "1.2.3-01",
        "1.2.3-alpha..beta",
        " 1.2.3",
        "1.2.3 ",
        None,  # type: ignore
    ],
)
def test_parse_version_invalid(raw):
    with pytest.raises((ValueError, TypeError)):
        parse_version(raw)


@pytest.mark.parametrize(
    "v1,v2,expected",
    [
        ("1.0.0", "1.0.0", 0),
        ("1.0.0", "2.0.0", -1),
        ("2.0.0", "1.0.0", 1),
        ("1.2.3", "1.2.4", -1),
        ("1.2.4", "1.2.3", 1),
        ("1.0.0-alpha", "1.0.0", -1),
        ("1.0.0", "1.0.0-alpha", 1),
        ("1.0.0-alpha", "1.0.0-alpha.1", -1),
        ("1.0.0-alpha.1", "1.0.0-alpha", 1),
        ("1.0.0-alpha.1", "1.0.0-beta", -1),
        ("1.0.0-2", "1.0.0-10", -1),
        ("1.0.0-10", "1.0.0-2", 1),
        ("1.0.0-2", "1.0.0-alpha", -1),
        ("1.0.0-alpha", "1.0.0-2", 1),
        ("1.0.0+build1", "1.0.0+build2", 0),
    ],
)
def test_compare_versions(v1, v2, expected):
    assert compare_versions(v1, v2) == expected


@pytest.mark.parametrize(
    "version,range_expr,expected",
    [
        ("1.2.3", "1.2.3", True),
        ("1.2.3", "=1.2.3", True),
        ("1.2.4", "1.2.3", False),
        ("1.2.3", ">=1.2.0 <1.3.0", True),
        ("1.3.0", ">=1.2.0 <1.3.0", False),
        ("1.2.3", "1.2.3 || 1.3.0", True),
        ("1.3.0", "1.2.3 || 1.3.0", True),
        ("1.4.0", "1.2.3 || 1.3.0", False),
        # Caret tests
        ("1.2.3", "^1.2.3", True),
        ("1.9.9", "^1.2.3", True),
        ("2.0.0", "^1.2.3", False),
        ("0.2.3", "^0.2.3", True),
        ("0.2.4", "^0.2.3", False),
        ("0.0.3", "^0.0.3", True),
        ("0.0.4", "^0.0.3", False),
        # Tilde tests
        ("1.2.3", "~1.2.3", True),
        ("1.2.9", "~1.2.3", True),
        ("1.3.0", "~1.2.3", False),
        # Pre-release matching rule tests
        ("1.2.3-alpha.1", ">=1.0.0 <2.0.0", False),
        ("1.2.3-alpha.1", ">=1.2.3-alpha.0 <2.0.0", True),
        ("1.2.4-alpha.1", ">=1.2.3-alpha.0 <2.0.0", False),
        ("1.2.3-alpha.1", "^1.2.3-alpha.0", True),
        ("1.2.3-alpha.1", "^1.2.3", False),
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
        "invalid_range",
    ],
)
def test_satisfies_invalid_range(range_expr):
    with pytest.raises(ValueError):
        satisfies("1.0.0", range_expr)


@pytest.mark.parametrize(
    "version,range_expr",
    [
        ("invalid", "1.0.0"),
        ("1.0.0", "invalid"),
    ],
)
def test_satisfies_invalid_inputs(version, range_expr):
    with pytest.raises(ValueError):
        satisfies(version, range_expr)
