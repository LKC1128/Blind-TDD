import pytest
from solution import merge3


def test_basic_clean_merge():
    base = "line1\nline2\nline3\n"
    ours = "line1\nmodified2\nline3\n"
    theirs = "line1\nline2\nline3_changed\n"
    merged, conflict = merge3(base, ours, theirs)
    assert not conflict
    assert "modified2" in merged
    assert "line3_changed" in merged


def test_conflict_with_base_label():
    base = "line1\nline2\nline3\n"
    ours = "line1\nmodified_ours\nline3\n"
    theirs = "line1\nmodified_theirs\nline3\n"
    merged, conflict = merge3(base, ours, theirs, ours_label="OURS", theirs_label="THEIRS", base_label="BASE")
    assert conflict
    assert "<<<<<<< OURS\n" in merged
    assert "modified_ours\n" in merged
    assert "||||||| BASE\n" in merged
    assert "line2\n" in merged
    assert "=======\n" in merged
    assert "modified_theirs\n" in merged
    assert ">>>>>>> THEIRS\n" in merged


def test_conflict_without_base_label():
    base = "line1\nline2\nline3\n"
    ours = "line1\nmodified_ours\nline3\n"
    theirs = "line1\nmodified_theirs\nline3\n"
    merged, conflict = merge3(base, ours, theirs, base_label=None)
    assert conflict
    assert "<<<<<<< OURS\n" in merged
    assert "|||||||" not in merged
    assert "line2\n" not in merged
    assert "=======\n" in merged
    assert ">>>>>>> THEIRS\n" in merged


def test_unilateral_change():
    base = "line1\nline2\nline3\n"
    ours = "line1\nline2\nline3\n"
    theirs = "line1\nmodified\nline3\n"
    merged, conflict = merge3(base, ours, theirs)
    assert not conflict
    assert "modified" in merged


def test_identical_bilateral():
    base = "line1\nline2\nline3\n"
    ours = "line1\nchanged\nline3\n"
    theirs = "line1\nchanged\nline3\n"
    merged, conflict = merge3(base, ours, theirs)
    assert not conflict
    assert merged == "line1\nchanged\nline3\n"


@pytest.mark.parametrize(
    "base,ours,theirs,expected_conflict,check_sub",
    [
        ("a\nb\nc\n", "a\nx\nc\n", "a\ny\nc\n", True, "x"),
        ("a\nb\nc\n", "a\nx\nc\n", "a\nb\nc\n", False, "x"),
        ("a\nb\nc\n", "a\nb\nc\n", "a\ny\nc\n", False, "y"),
        ("a\nb\nc\n", "a\nx\nc\n", "a\nx\nc\n", False, "x"),
    ],
)
def test_various_scenarios(base, ours, theirs, expected_conflict, check_sub):
    merged, conflict = merge3(base, ours, theirs)
    assert conflict == expected_conflict
    assert check_sub in merged
