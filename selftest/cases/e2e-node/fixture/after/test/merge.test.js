'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { Interval, mergeIntervals } = require('../src/intervals.js');

const plain = (items) => items.map((iv) => [iv.start, iv.end]);

test('merge touching intervals', () => {
  assert.deepEqual(plain(mergeIntervals([new Interval(0, 5), new Interval(5, 9)])), [[0, 9]]);
});

test('merge gap stays split', () => {
  assert.deepEqual(plain(mergeIntervals([new Interval(0, 5), new Interval(6, 9)])), [[0, 5], [6, 9]]);
});

test('merge nested', () => {
  assert.deepEqual(plain(mergeIntervals([new Interval(0, 10), new Interval(2, 3)])), [[0, 10]]);
});

test('merge empty', () => {
  assert.deepEqual(mergeIntervals([]), []);
});

test('merge unsorted input', () => {
  const out = mergeIntervals([new Interval(10, 12), new Interval(0, 3), new Interval(5, 6)]);
  assert.deepEqual(out.map((iv) => iv.start), [0, 5, 10]);
});

test('merge same start', () => {
  assert.deepEqual(plain(mergeIntervals([new Interval(0, 4), new Interval(0, 9)])), [[0, 9]]);
});
