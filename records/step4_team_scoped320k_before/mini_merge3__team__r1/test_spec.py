import pytest
from solution import merge3


def test_basic_clean_merge():
    base = "line1\nline2\nline3\n"
    ours = "line1\nmodified2\nline3\n"
    theirs = "line1\nline2\nline3\n"
    merged, conflict = merge3(base, ours, theirs)
    assert merged == "line1\nmodified2\nline3\n"
    assert conflict is False


def test_identical_bilateral():
    base = "line1\nline2\nline3\n"
    ours = "line1\nmodified2\nline3\n"
    theirs = "line1\nmodified2\nline3\n"
    merged, conflict = merge3(base, ours, theirs)
    assert merged == "line1\nmodified2\nline3\n"
    assert conflict is False


def test_unilateral_ours_theirs():
    base = "line1\nline2\nline3\n"
    ours = "modified1\nline2\nline3\n"
    theirs = "line1\nline2\nmodified3\n"
    merged, conflict = merge3(base, ours, theirs)
    assert merged == "modified1\nline2\nmodified3\n"
    assert conflict is False


def test_conflict_basic():
    base = "line1\nline2\nline3\n"
    ours = "line1\nours_change\nline3\n"
    theirs = "line1\ntheirs_change\nline3\n"
    merged, conflict = merge3(base, ours, theirs, base_label="BASE")
    assert conflict is True
    expected = (
        "<<<<<<< OURS\n"
        "ours_change\n"
        "||||||| BASE\n"
        "line2\n"
        "=======\n"
        "theirs_change\n"
        ">>>>>>> THEIRS\n"
    )
    assert merged == expected


def test_conflict_no_base_label():
    base = "line1\nline2\nline3\n"
    ours = "line1\nours_change\nline3\n"
    theirs = "line1\ntheirs_change\nline3\n"
    merged, conflict = merge3(base, ours, theirs, base_label=None)
    assert conflict is True
    expected = (
        "<<<<<<< OURS\n"
        "ours_change\n"
        "=======\n"
        "theirs_change\n"
        ">>>>>>> THEIRS\n"
    )
    assert merged == expected


def test_pure_insertions():
    base = "line1\nline3\n"
    ours = "line1\nline2_ours\nline3\n"
    theirs = "line1\nline2_theirs\nline3\n"
    merged, conflict = merge3(base, ours, theirs, base_label="BASE")
    assert conflict is True
    expected = (
        "<<<<<<< OURS\n"
        "line2_ours\n"
        "||||||| BASE\n"
        "=======\n"
        "line2_theirs\n"
        ">>>>>>> THEIRS\n"
    )
    assert merged == expected


def test_pure_insertions_identical():
    base = "line1\nline3\n"
    ours = "line1\nline2_both\nline3\n"
    theirs = "line1\nline2_both\nline3\n"
    merged, conflict = merge3(base, ours, theirs, base_label="BASE")
    assert conflict is False
    assert merged == "line1\nline2_both\nline3\n"


def test_overlapping_edits_and_prefix_suffix_trimming():
    base = "line1\nline2\nline3\nline4\n"
    ours = "line1\ncommon_prefix\nours_diff\ncommon_suffix\nline4\n"
    theirs = "line1\ncommon_prefix\ntheirs_diff\ncommon_suffix\nline4\n"
    merged, conflict = merge3(base, ours, theirs, base_label="BASE")
    assert conflict is True
    expected = (
        "line1\n"
        "common_prefix\n"
        "<<<<<<< OURS\n"
        "ours_diff\n"
        "||||||| BASE\n"
        "line2\n"
        "line3\n"
        "=======\n"
        "theirs_diff\n"
        ">>>>>>> THEIRS\n"
        "common_suffix\n"
        "line4\n"
    )
    assert merged == expected


def test_empty_base():
    base = ""
    ours = "inserted_ours\n"
    theirs = "inserted_theirs\n"
    merged, conflict = merge3(base, ours, theirs, base_label="BASE")
    assert conflict is True
    expected = (
        "<<<<<<< OURS\n"
        "inserted_ours\n"
        "||||||| BASE\n"
        "=======\n"
        "inserted_theirs\n"
        ">>>>>>> THEIRS\n"
    )
    assert merged == expected


def test_empty_sides_participate_in_conflict():
    base = "line1\nline2\nline3\n"
    ours = "line1\nline3\n"
    theirs = "line1\ntheirs_change\nline3\n"
    merged, conflict = merge3(base, ours, theirs, base_label="BASE")
    assert conflict is True
    expected = (
        "<<<<<<< OURS\n"
        "||||||| BASE\n"
        "line2\n"
        "=======\n"
        "theirs_change\n"
        ">>>>>>> THEIRS\n"
        "line3\n"
    )
    assert merged == expected


def test_transitive_overlap_grouping():
    base = "a\nb\nc\nd\ne\n"
    ours = "a\nx1\nx2\nd\ne\n"
    theirs = "a\nb\ny2\ny3\ne\n"
    merged, conflict = merge3(base, ours, theirs, base_label="BASE")
    assert conflict is True
    assert merged.startswith("a\n")
    assert merged.endswith("e\n")
