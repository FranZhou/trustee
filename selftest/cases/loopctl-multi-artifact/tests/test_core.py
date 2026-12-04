import unittest

from intervals import Interval, contains, overlaps


class TestInterval(unittest.TestCase):
    def test_interval_rejects_inverted_bounds(self):
        with self.assertRaises(ValueError):
            Interval(10, 5)

    def test_contains_inclusive_bounds(self):
        self.assertTrue(contains(Interval(0, 10), Interval(0, 10)))
        self.assertFalse(contains(Interval(0, 10), Interval(5, 11)))

    def test_overlaps_touching_endpoints_count(self):
        self.assertTrue(overlaps(Interval(0, 5), Interval(5, 9)))
        self.assertFalse(overlaps(Interval(0, 4), Interval(5, 9)))
