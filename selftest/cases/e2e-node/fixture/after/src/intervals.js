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

/**
 * 合并重叠或首尾相接的闭区间，返回按起点升序的新数组。
 * 闭区间语义下 [0,5] 与 [5,9] 相接必须合并；相隔 1 个单位的 [0,5] 与 [6,9] 保持断开。
 */
function mergeIntervals(items) {
  if (items.length === 0) {
    return [];
  }
  const ordered = items.slice().sort((a, b) => a.start - b.start || a.end - b.end);
  const merged = [ordered[0]];
  for (let i = 1; i < ordered.length; i += 1) {
    const cur = ordered[i];
    const last = merged[merged.length - 1];
    if (cur.start <= last.end) {
      if (cur.end > last.end) {
        merged[merged.length - 1] = new Interval(last.start, cur.end);
      }
    } else {
      merged.push(cur);
    }
  }
  return merged;
}

module.exports = { Interval, contains, overlaps, mergeIntervals };
