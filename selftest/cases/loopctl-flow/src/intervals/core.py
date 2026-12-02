from dataclasses import dataclass


@dataclass(frozen=True)
class Interval:
    start: int
    end: int

    def __post_init__(self):
        if self.start > self.end:
            raise ValueError(f"start > end: {self.start} > {self.end}")


def contains(outer: Interval, inner: Interval) -> bool:
    return outer.start <= inner.start and inner.end <= outer.end


def overlaps(a: Interval, b: Interval) -> bool:
    return a.start <= b.end and b.start <= a.end


def merge_intervals(items: list["Interval"]) -> list["Interval"]:
    """合并重叠或首尾相接的闭区间，返回按起点升序的结果。

    闭区间语义下 [0,5] 与 [5,9] 相接，必须合并；
    相隔 1 个单位（[0,5] 与 [6,9]）则保持断开。
    """
    if not items:
        return []
    ordered = sorted(items, key=lambda iv: (iv.start, iv.end))
    merged = [ordered[0]]
    for cur in ordered[1:]:
        last = merged[-1]
        if cur.start <= last.end:
            if cur.end > last.end:
                merged[-1] = Interval(last.start, cur.end)
        else:
            merged.append(cur)
    return merged
