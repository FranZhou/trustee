from intervals import Interval, merge_intervals


def test_merge_touching():
    assert merge_intervals([Interval(0, 5), Interval(5, 9)]) == [Interval(0, 9)]


def test_merge_gap_stays_split():
    assert merge_intervals([Interval(0, 5), Interval(6, 9)]) == [
        Interval(0, 5),
        Interval(6, 9),
    ]


def test_merge_nested():
    assert merge_intervals([Interval(0, 10), Interval(2, 3)]) == [Interval(0, 10)]


def test_merge_empty():
    assert merge_intervals([]) == []


def test_merge_unsorted_input():
    out = merge_intervals([Interval(10, 12), Interval(0, 3), Interval(5, 6)])
    assert [i.start for i in out] == [0, 5, 10]


def test_merge_same_start():
    assert merge_intervals([Interval(0, 4), Interval(0, 9)]) == [Interval(0, 9)]
