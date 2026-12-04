import unittest

from textkit import wrap


class TestWrap(unittest.TestCase):
    def test_wraps_on_word_boundary(self):
        self.assertEqual(wrap("the quick brown fox jumps", 10),
                         ["the quick", "brown fox", "jumps"])

    def test_rejects_non_positive_width(self):
        with self.assertRaises(ValueError):
            wrap("anything", 0)
