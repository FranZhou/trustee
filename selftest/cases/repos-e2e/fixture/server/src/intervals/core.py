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
