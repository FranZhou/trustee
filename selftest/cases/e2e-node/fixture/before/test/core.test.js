'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { Interval, contains, overlaps } = require('../src/intervals.js');

test('interval rejects inverted bounds', () => {
  assert.throws(() => new Interval(10, 5), RangeError);
});

test('contains inclusive bounds', () => {
  assert.equal(contains(new Interval(0, 10), new Interval(0, 10)), true);
  assert.equal(contains(new Interval(0, 10), new Interval(5, 11)), false);
});

test('overlaps touching endpoints count', () => {
  assert.equal(overlaps(new Interval(0, 5), new Interval(5, 9)), true);
  assert.equal(overlaps(new Interval(0, 4), new Interval(5, 9)), false);
});
