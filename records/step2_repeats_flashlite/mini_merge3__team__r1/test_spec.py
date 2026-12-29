import unittest
from solution import merge3


class TestThreeWayMergeComprehensive(unittest.TestCase):
    def test_clean_unilateral_ours(self):
        base = "line1\nline2\nline3\n"
        ours = "line1\nmodified2\nline3\n"
        theirs = "line1\nline2\nline3\n"
        res, conflict = merge3(base, ours, theirs)
        self.assertEqual(res, "line1\nmodified2\nline3\n")
        self.assertFalse(conflict)

    def test_clean_unilateral_theirs(self):
        base = "line1\nline2\nline3\n"
        ours = "line1\nline2\nline3\n"
        theirs = "line1\nmodified2\nline3\n"
        res, conflict = merge3(base, ours, theirs)
        self.assertEqual(res, "line1\nmodified2\nline3\n")
        self.assertFalse(conflict)

    def test_clean_identical_bilateral(self):
        base = "line1\nline2\nline3\n"
        ours = "line1\nmodified2\nline3\n"
        theirs = "line1\nmodified2\nline3\n"
        res, conflict = merge3(base, ours, theirs)
        self.assertEqual(res, "line1\nmodified2\nline3\n")
        self.assertFalse(conflict)

    def test_clean_disjoint_edits(self):
        base = "1\n2\n3\n4\n5\n"
        ours = "1\nours2\n3\n4\n5\n"
        theirs = "1\n2\n3\ntheirs4\n5\n"
        res, conflict = merge3(base, ours, theirs)
        self.assertEqual(res, "1\nours2\n3\ntheirs4\n5\n")
        self.assertFalse(conflict)

    def test_conflict_basic_with_base_label(self):
        base = "line1\nline2\nline3\n"
        ours = "line1\nours_change\nline3\n"
        theirs = "line1\ntheirs_change\nline3\n"
        res, conflict = merge3(base, ours, theirs, ours_label="OURS", theirs_label="THEIRS", base_label="BASE")
        expected = (
            "line1\n"
            "<<<<<<< OURS\n"
            "ours_change\n"
            "||||||| BASE\n"
            "line2\n"
            "=======\n"
            "theirs_change\n"
            ">>>>>>> THEIRS\n"
            "line3\n"
        )
        self.assertEqual(res, expected)
        self.assertTrue(conflict)

    def test_conflict_omit_base_label(self):
        base = "line1\nline2\nline3\n"
        ours = "line1\nours_change\nline3\n"
        theirs = "line1\ntheirs_change\nline3\n"
        res, conflict = merge3(base, ours, theirs, ours_label="OURS", theirs_label="THEIRS", base_label=None)
        expected = (
            "line1\n"
            "<<<<<<< OURS\n"
            "ours_change\n"
            "=======\n"
            "theirs_change\n"
            ">>>>>>> THEIRS\n"
            "line3\n"
        )
        self.assertEqual(res, expected)
        self.assertTrue(conflict)

    def test_conflict_common_prefix_and_suffix(self):
        base = "line1\nshared_start\nbase_mid\nshared_end\nline5\n"
        ours = "line1\nshared_start\nours_mid\nshared_end\nline5\n"
        theirs = "line1\nshared_start\ntheirs_mid\nshared_end\nline5\n"
        res, conflict = merge3(base, ours, theirs, ours_label="O", theirs_label="T", base_label="B")
        expected = (
            "line1\n"
            "shared_start\n"
            "<<<<<<< O\n"
            "ours_mid\n"
            "||||||| B\n"
            "base_mid\n"
            "=======\n"
            "theirs_mid\n"
            ">>>>>>> T\n"
            "shared_end\n"
            "line5\n"
        )
        self.assertEqual(res, expected)
        self.assertTrue(conflict)

    def test_empty_side_participates(self):
        base = "line1\nline2\nline3\n"
        ours = "line1\nline3\n"
        theirs = "line1\nline2_mod\nline3\n"
        res, conflict = merge3(base, ours, theirs, ours_label="O", theirs_label="T", base_label="B")
        self.assertTrue(conflict)
        expected = (
            "line1\n"
            "<<<<<<< O\n"
            "||||||| B\n"
            "line2\n"
            "=======\n"
            "line2_mod\n"
            ">>>>>>> T\n"
            "line3\n"
        )
        self.assertEqual(res, expected)


if __name__ == "__main__":
    unittest.main()
