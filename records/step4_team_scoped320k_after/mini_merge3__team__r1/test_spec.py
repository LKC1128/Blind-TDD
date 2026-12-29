import pytest
from solution import merge3


def test_basic_clean_merge():
    """Test a simple clean merge where one side makes changes and the other doesn't."""
    base = "line1\nline2\nline3\n"
    ours = "line1\nline2_modified\nline3\n"
    theirs = "line1\nline2\nline3\n"
    
    merged, has_conflict = merge3(base, ours, theirs)
    assert not has_conflict
    assert merged == "line1\nline2_modified\nline3\n"


def test_identical_bilateral_changes():
    """Test identical changes made by both ours and theirs."""
    base = "line1\nline2\nline3\n"
    ours = "line1\nmodified\nline3\n"
    theirs = "line1\nmodified\nline3\n"
    
    merged, has_conflict = merge3(base, ours, theirs)
    assert not has_conflict
    assert merged == "line1\nmodified\nline3\n"


def test_disjoint_changes():
    """Test non-overlapping changes on different parts of the file."""
    base = "line1\nline2\nline3\nline4\n"
    ours = "line1_ours\nline2\nline3\nline4\n"
    theirs = "line1\nline2\nline3\nline4_theirs\n"
    
    merged, has_conflict = merge3(base, ours, theirs)
    assert not has_conflict
    assert merged == "line1_ours\nline2\nline3\nline4_theirs\n"


def test_conflict_basic():
    """Test a conflicting change on the same line."""
    base = "line1\nline2\nline3\n"
    ours = "line1\nline2_ours\nline3\n"
    theirs = "line1\nline2_theirs\nline3\n"
    
    merged, has_conflict = merge3(base, ours, theirs, base_label="BASE")
    assert has_conflict
    expected = (
        "<<<<<<< OURS\n"
        "line2_ours\n"
        "||||||| BASE\n"
        "line2\n"
        "=======\n"
        "line2_theirs\n"
        ">>>>>>> THEIRS\n"
    )
    assert merged == expected


def test_conflict_without_base_label():
    """Test conflict when base_label is None (default)."""
    base = "line1\nline2\nline3\n"
    ours = "line1\nline2_ours\nline3\n"
    theirs = "line1\nline2_theirs\nline3\n"
    
    merged, has_conflict = merge3(base, ours, theirs, base_label=None)
    assert has_conflict
    expected = (
        "<<<<<<< OURS\n"
        "line2_ours\n"
        "=======\n"
        "line2_theirs\n"
        ">>>>>>> THEIRS\n"
    )
    assert merged == expected


def test_custom_labels():
    """Test custom labels for ours, theirs, and base."""
    base = "base_line\n"
    ours = "our_line\n"
    theirs = "their_line\n"
    
    merged, has_conflict = merge3(
        base, ours, theirs,
        ours_label="FEATURE",
        theirs_label="MAIN",
        base_label="ANCESTOR"
    )
    assert has_conflict
    expected = (
        "<<<<<<< FEATURE\n"
        "our_line\n"
        "||||||| ANCESTOR\n"
        "base_line\n"
        "=======\n"
        "their_line\n"
        ">>>>>>> MAIN\n"
    )
    assert merged == expected


def test_common_prefix_suffix_trimming_in_conflict():
    """Test that common whole-line prefix and suffix are factored out of conflict blocks."""
    base = "common_start\nline2\ncommon_end\n"
    ours = "common_start\nline2_ours_a\nline2_ours_b\ncommon_end\n"
    theirs = "common_start\nline2_theirs_a\nline2_theirs_b\ncommon_end\n"
    
    merged, has_conflict = merge3(base, ours, theirs, base_label="BASE")
    assert has_conflict
    # common_start\n should be outside conflict at start, common_end\n at end
    expected = (
        "common_start\n"
        "<<<<<<< OURS\n"
        "line2_ours_a\n"
        "line2_ours_b\n"
        "||||||| BASE\n"
        "line2\n"
        "=======\n"
        "line2_theirs_a\n"
        "line2_theirs_b\n"
        ">>>>>>> THEIRS\n"
        "common_end\n"
    )
    assert merged == expected


def test_empty_sides():
    """Test handling of empty strings or sides deleting lines."""
    base = "line1\nline2\n"
    ours = ""
    theirs = "line1\nline2\nline3\n"
    
    merged, has_conflict = merge3(base, ours, theirs, base_label="BASE")
    assert has_conflict
    # Entire base is removed by ours, extended by theirs
    expected = (
        "<<<<<<< OURS\n"
        "||||||| BASE\n"
        "line1\n"
        "line2\n"
        "=======\n"
        "line1\n"
        "line2\n"
        "line3\n"
        ">>>>>>> THEIRS\n"
    )
    assert merged == expected


def test_pure_insertion():
    """Test pure insertions at the same position."""
    base = "line1\nline2\n"
    ours = "line1\ninserted_ours\nline2\n"
    theirs = "line1\ninserted_theirs\nline2\n"
    
    merged, has_conflict = merge3(base, ours, theirs, base_label="BASE")
    assert has_conflict
    expected = (
        "line1\n"
        "<<<<<<< OURS\n"
        "inserted_ours\n"
        "||||||| BASE\n"
        "=======\n"
        "inserted_theirs\n"
        ">>>>>>> THEIRS\n"
        "line2\n"
    )
    assert merged == expected


def test_line_terminators_preserved():
    """Test that LF line endings are correctly handled and preserved."""
    base = "a\nb\nc\n"
    ours = "a\nb_mod\nc\n"
    theirs = "a\nb\nc\n"
    
    merged, has_conflict = merge3(base, ours, theirs)
    assert not has_conflict
    assert merged == "a\nb_mod\nc\n"
