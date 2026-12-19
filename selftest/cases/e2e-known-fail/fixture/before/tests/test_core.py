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

    def test_legacy_gap_expectation_pending(self):
        # 既有失败（基线即 FAIL）：历史口径认为相接端点不算重叠，
        # 与闭区间契约 CON-01 冲突；本轮不修它，保留为已知红。
        self.assertFalse(overlaps(Interval(0, 5), Interval(5, 9)))
