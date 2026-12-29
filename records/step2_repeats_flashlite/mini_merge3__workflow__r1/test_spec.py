import pytest
from solution import merge3


def test_merge3_identical():
    base = "line1\nline2\n"
    ours = "line1\nline2\n"
    theirs = "line1\nline2\n"
    res, conflict = merge3(base, ours, theirs)
    assert res == "line1\nline2\n"
    assert conflict is False


def test_merge3_unilateral_ours():
    base = "line1\nline2\n"
    ours = "line1\nmodified\n"
    theirs = "line1\nline2\n"
    res, conflict = merge3(base, ours, theirs)
    assert res == "line1\nmodified\n"
    assert conflict is False


def test_merge3_unilateral_theirs():
    base = "line1\nline2\n"
    ours = "line1\nline2\n"
    theirs = "line1\nchanged\n"
    res, conflict = merge3(base, ours, theirs)
    assert res == "line1\nchanged\n"
    assert conflict is False


def test_merge3_identical_bilateral():
    base = "line1\nline2\n"
    ours = "line1\nupdated\n"
    theirs = "line1\nupdated\n"
    res, conflict = merge3(base, ours, theirs)
    assert res == "line1\nupdated\n"
    assert conflict is False


def test_merge3_conflict_basic():
    base = "line1\nline2\nline3\n"
    ours = "line1\nours_change\nline3\n"
    theirs = "line1\ntheirs_change\nline3\n"
    res, conflict = merge3(base, ours, theirs, ours_label="OUR", theirs_label="THEIR", base_label="BASE")
    assert conflict is True
    assert "<<<<<<< OUR\n" in res
    assert "ours_change\n" in res
    assert "||||||| BASE\n" in res
    assert "line2\n" in res
    assert "=======\n" in res
    assert "theirs_change\n" in res
    assert ">>>>>>> THEIR\n" in res


def test_merge3_conflict_no_base_label():
    base = "line1\nline2\n"
    ours = "line1\nours_change\n"
    theirs = "line1\ntheirs_change\n"
    res, conflict = merge3(base, ours, theirs, base_label=None)
    assert conflict is True
    assert "<<<<<<< OURS\n" in res
    assert "|||||||" not in res
    assert "=======\n" in res
    assert ">>>>>>> THEIRS\n" in res


@pytest.mark.parametrize(
    "base,ours,theirs,expected_conflict",
    [
        ("", "a\n", "b\n", True),
        ("a\n", "", "", False),
        ("a\n", "a\n", "a\n", False),
    ],
)
def test_merge3_edge_cases(base, ours, theirs, expected_conflict):
    res, conflict = merge3(base, ours, theirs)
    assert conflict == expected_conflict
