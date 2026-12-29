import pytest
from solution import compare_versions, parse_version, satisfies


def test_parse_valid_versions():
    assert parse_version("0.0.0") == (0, 0, 0, (), "")
    assert parse_version("1.2.3") == (1, 2, 3, (), "")
    assert parse_version("1.2.3-alpha.1.01a+build.007") == (1, 2, 3, ("alpha", 1, "01a"), "build.007")
    assert parse_version("1.0.0-0") == (1, 0, 0, (0,), "")
    assert parse_version("1.0.0-x-y-z.--") == (1, 0, 0, ("x-y-z", "--"), "")


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "1.2",
        "v1.2.3",
        " 1.2.3",
        "1.2.3 ",
        "01.2.3",
        "1.02.3",
        "1.2.03",
        "-1.2.3",
        "+1.2.3",
        "1.2.3-",
        "1.2.3+",
        "1.2.3-01",
        "1.2.3-alpha..1",
        "1.2.3+build..1",
        "1.2.3-alpha_1",
        "1.2.3+build_1",
    ],
)
def test_parse_invalid_versions(bad):
    with pytest.raises(ValueError):
        parse_version(bad)


def test_compare_precedence_rules():
    assert compare_versions("1.0.0", "1.0.0") == 0
    assert compare_versions("1.0.0+20130313", "1.0.0+exp.sha") == 0
    assert compare_versions("1.0.0-alpha", "1.0.0") == -1
    assert compare_versions("1.0.0", "1.0.0-alpha") == 1
    assert compare_versions("1.0.0-alpha", "1.0.0-alpha.1") == -1
    assert compare_versions("1.0.0-alpha.1", "1.0.0-alpha.beta") == -1
    assert compare_versions("1.0.0-alpha.2", "1.0.0-alpha.10") == -1
    assert compare_versions("1.0.0-1", "1.0.0-alpha") == -1
    assert compare_versions("1.0.0-beta.2", "1.0.0-beta.11") == -1
    assert compare_versions("1.0.0-rc.1", "1.0.0") == -1


def test_satisfies_basic_and_logical_ops():
    assert satisfies("1.2.3", "1.2.3") is True
    assert satisfies("1.2.3+meta", "=1.2.3") is True
    assert satisfies("1.2.4", ">=1.2.0 <1.3.0") is True
    assert satisfies("1.3.0", ">=1.2.0 <1.3.0") is False
    assert satisfies("2.1.0", ">=1.0.0 <1.5.0 || >=2.0.0 <2.2.0") is True
    assert satisfies("1.8.0", ">=1.0.0 <1.5.0 || >=2.0.0 <2.2.0") is False


def test_satisfies_caret_edge_cases():
    assert satisfies("1.9.9", "^1.2.3") is True
    assert satisfies("2.0.0", "^1.2.3") is False
    assert satisfies("2.0.0-alpha.1", "^1.2.3") is False
    assert satisfies("0.2.9", "^0.2.3") is True
    assert satisfies("0.3.0", "^0.2.3") is False
    assert satisfies("0.3.0-alpha.1", "^0.2.3") is False
    assert satisfies("0.0.3", "^0.0.3") is True
    assert satisfies("0.0.4", "^0.0.3") is False
    assert satisfies("0.0.4-alpha.1", "^0.0.3") is False


def test_satisfies_tilde_edge_cases():
    assert satisfies("1.2.9", "~1.2.3") is True
    assert satisfies("1.3.0", "~1.2.3") is False
    assert satisfies("1.3.0-alpha.1", "~1.2.3") is False
    assert satisfies("0.0.9", "~0.0.3") is True
    assert satisfies("0.1.0", "~0.0.3") is False


def test_satisfies_prerelease_matching_rule():
    # Pre-release must match a comparator with pre-release on the SAME major.minor.patch
    assert satisfies("1.2.3-alpha.1", ">=1.0.0 <2.0.0") is False
    assert satisfies("1.2.3-alpha.1", "^1.2.0") is False
    assert satisfies("1.2.3-alpha.1", ">=1.2.3-alpha.0 <2.0.0") is True
    assert satisfies("1.2.4-alpha.1", ">=1.2.3-alpha.0 <2.0.0") is False
    assert satisfies("1.2.3-beta.1", "^1.2.3-alpha.1") is True
    assert satisfies("1.2.4-beta.1", "^1.2.3-alpha.1") is False
    # OR branch: second branch permits pre-release on 2.0.0
    assert satisfies("2.0.0-rc.2", "^1.0.0 || >=2.0.0-rc.1 <2.0.0") is True
    # Upper bound with pre-release on same tuple still allows matching if < target
    assert satisfies("2.0.0-alpha.1", ">=1.0.0 <2.0.0-beta.1") is True
    assert satisfies("2.0.0-beta.1", ">=1.0.0 <2.0.0-beta.1") is False


@pytest.mark.parametrize(
    "bad_expr",
    [
        "", "   ", ">=1.0.0 ||", "|| >=1.0.0", "==1.0.0", "^1.2", ">=1.0.0-01",
        ">=1.0.0 || nonsense", "<1.0.0 nonsense",
    ],
)
def test_satisfies_invalid_range_raises(bad_expr):
    with pytest.raises(ValueError):
        satisfies("1.0.0", bad_expr)
