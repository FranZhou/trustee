"""闭区间工具。区间用 (start, end) 表示，两端都包含。"""
from .core import Interval, contains, merge_intervals, overlaps

__all__ = ["Interval", "contains", "overlaps", "merge_intervals"]
