import pytest
from solution import merge3


def test_basic_clean_merge():
    base = "line1\nline2\nline3\n"
    ours = "line1\nmodified2\nline3\n"
    theirs = "line1\nline2\nline3_new\n"
    # Non-overlapping edits
    merged, conflict = merge3(base, ours, theirs, ours_label="O", theirs_label="T")
    assert not conflict
    assert "modified2" in merged
    assert "line3_new" in merged


def test_identical_bilateral_change():
    base = "line1\nline2\nline3\n"
    ours = "line1\nchanged\nline3\n"
    theirs = "line1\nchanged\nline3\n"
    merged, conflict = merge3(base, ours, theirs)
    assert not conflict
    assert merged == "line1\nchanged\nline3\n"


def test_unilateral_change():
    base = "line1\nline2\nline3\n"
    ours = "line1\nchanged\nline3\n"
    theirs = "line1\nline2\nline3\n"
    merged, conflict = merge3(base, ours, theirs)
    assert not conflict
    assert merged == "line1\nchanged\nline3\n"


def test_conflict_basic_with_base():
    base = "line1\nline2\nline3\n"
    ours = "line1\nours_edit\nline3\n"
    theirs = "line1\ntheirs_edit\nline3\n"
    merged, conflict = merge3(base, ours, theirs, ours_label="OURS", theirs_label="THEIRS", base_label="BASE")
    assert conflict
    assert "<<<<<<< OURS" in merged
    assert "ours_edit\n" in merged
    assert "||||||| BASE" in merged
    assert "line2\n" in merged
    assert "=======\n" in merged
    assert "theirs_edit\n" in merged
    assert ">>>>>>> THEIRS" in merged


def test_conflict_without_base():
    base = "line1\nline2\nline3\n"
    ours = "line1\nours_edit\nline3\n"
    theirs = "line1\ntheirs_edit\nline3\n"
    merged, conflict = merge3(base, ours, theirs, ours_label="O", theirs_label="T", base_label=None)
    assert conflict
    assert "<<<<<<< O" in merged
    assert "|||||||" not in merged
    assert "=======" in merged
    assert ">>>>>>> T" in merged


@pytest.mark.parametrize(
    "base,ours,theirs,expected_conflict",
    [
        (
            "a\nb\nc\n",
            "a\nx\nc\n",
            "a\ny\nc\n",
            True,
        ),
        (
            "line1\n",
            "line1\nadded1\n",
            "line1\nadded2\n",
            True,
        ),
    ],
)
def test_parametrized_merges(base, ours, theirs, expected_conflict):
    _, conflict = merge3(base, ours, theirs)
    assert conflict == expected_conflict
