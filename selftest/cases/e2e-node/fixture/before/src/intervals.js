'use strict';

class Interval {
  constructor(start, end) {
    if (start > end) {
      throw new RangeError(`start > end: ${start} > ${end}`);
    }
    this.start = start;
    this.end = end;
    Object.freeze(this);
  }
}

function contains(outer, inner) {
  return outer.start <= inner.start && inner.end <= outer.end;
}

function overlaps(a, b) {
  return a.start <= b.end && b.start <= a.end;
}

module.exports = { Interval, contains, overlaps };
