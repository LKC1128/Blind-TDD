import unittest
from solution import merge3


class TestMerge3Spec(unittest.TestCase):
    """Comprehensive test suite for merge3 based on SPEC.md."""

    def test_clean_merge_unilateral_ours(self):
        base = "line1\nline2\nline3\n"
        ours = "line1\nmodified2\nline3\n"
        theirs = "line1\nline2\nline3\n"
        merged, conflict = merge3(base, ours, theirs)
        self.assertEqual(merged, "line1\nmodified2\nline3\n")
        self.assertFalse(conflict)

    def test_clean_merge_unilateral_theirs(self):
        base = "line1\nline2\nline3\n"
        ours = "line1\nline2\nline3\n"
        theirs = "line1\nline2\nchanged2\n"
        merged, conflict = merge3(base, ours, theirs)
        self.assertEqual(merged, "line1\nline2\nchanged2\n")
        self.assertFalse(conflict)

    def test_clean_merge_identical_bilateral(self):
        base = "line1\nline2\nline3\n"
        ours = "line1\nnew2\nline3\n"
        theirs = "line1\nnew2\nline3\n"
        merged, conflict = merge3(base, ours, theirs)
        self.assertEqual(merged, "line1\nnew2\nline3\n")
        self.assertFalse(conflict)

    def test_conflict_structure_order(self):
        base = "line1\n"
        ours = "ours1\n"
        theirs = "theirs1\n"
        merged, conflict = merge3(
            base, ours, theirs,
            ours_label="MY_OURS",
            theirs_label="MY_THEIRS",
            base_label="MY_BASE"
        )
        self.assertTrue(conflict)
        expected = (
            "<<<<<<< MY_OURS\n"
            "ours1\n"
            "||||||| MY_BASE\n"
            "line1\n"
            "=======\n"
            "theirs1\n"
            ">>>>>>> MY_THEIRS\n"
        )
        self.assertEqual(merged, expected)

    def test_conflict_no_base_label(self):
        base = "line1\n"
        ours = "ours1\n"
        theirs = "theirs1\n"
        merged, conflict = merge3(
            base, ours, theirs,
            ours_label="OURS",
            theirs_label="THEIRS",
            base_label=None
        )
        self.assertTrue(conflict)
        expected = (
            "<<<<<<< OURS\n"
            "ours1\n"
            "=======\n"
            "theirs1\n"
            ">>>>>>> THEIRS\n"
        )
        self.assertEqual(merged, expected)

    def test_common_prefix_suffix_trimming(self):
        base = "prefix\nbase_mid\nsuffix\n"
        ours = "prefix\nours_mid\nsuffix\n"
        theirs = "prefix\ntheirs_mid\nsuffix\n"
        merged, conflict = merge3(
            base, ours, theirs,
            ours_label="O",
            theirs_label="T",
            base_label="B"
        )
        self.assertTrue(conflict)
        expected = (
            "prefix\n"
            "<<<<<<< O\n"
            "ours_mid\n"
            "||||||| B\n"
            "base_mid\n"
            "=======\n"
            "theirs_mid\n"
            ">>>>>>> T\n"
            "suffix\n"
        )
        self.assertEqual(merged, expected)

    def test_empty_side_in_conflict(self):
        base = "line1\n"
        ours = ""
        theirs = "changed1\n"
        merged, conflict = merge3(
            base, ours, theirs,
            ours_label="O",
            theirs_label="T",
            base_label="B"
        )
        self.assertTrue(conflict)
        expected = (
            "<<<<<<< O\n"
            "=======\n"
            "changed1\n"
            "||||||| B\n"
            "line1\n"
            ">>>>>>> T\n"
        )
        self.assertEqual(merged, expected)
