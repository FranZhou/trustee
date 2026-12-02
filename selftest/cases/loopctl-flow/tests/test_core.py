import pytest
from intervals import Interval, contains, overlaps


def test_interval_rejects_inverted_bounds():
    with pytest.raises(ValueError):
        Interval(10, 5)


def test_contains_inclusive_bounds():
    assert contains(Interval(0, 10), Interval(0, 10))
    assert not contains(Interval(0, 10), Interval(5, 11))


def test_overlaps_touching_endpoints_count():
    assert overlaps(Interval(0, 5), Interval(5, 9))
    assert not overlaps(Interval(0, 4), Interval(5, 9))
