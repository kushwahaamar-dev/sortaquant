import assert from 'node:assert/strict';
import test from 'node:test';
import { meanInterval, median, quantile, tQuantile } from '../js/stats.js';

const near = (a, b, tol = 1e-4) => assert.ok(Math.abs(a - b) < tol, `${a} vs ${b}`);

test('t quantiles match published tables', () => {
  near(tQuantile(0.975, 1), 12.7062, 1e-3);
  near(tQuantile(0.975, 2), 4.302653);
  near(tQuantile(0.975, 5), 2.570582);
  near(tQuantile(0.975, 10), 2.228139);
  near(tQuantile(0.975, 30), 2.042272);
  near(tQuantile(0.5, 7), 0, 1e-6);
});

test('interval of a small sample', () => {
  const r = meanInterval([1, 2, 3, 4, 5]);
  near(r.mean, 3);
  near(r.hi - r.mean, 2.776445 * Math.sqrt(2.5 / 5), 1e-4);
  assert.equal(meanInterval([4]).lo, null);
  assert.equal(meanInterval([]).mean, null);
});

test('looking at many widens the interval', () => {
  const one = meanInterval([1, 2, 3, 4, 5]);
  const many = meanInterval([1, 2, 3, 4, 5], 0.95, 36);
  assert.ok(many.hi - many.lo > one.hi - one.lo);
});

test('median and quantile', () => {
  assert.equal(median([3, 1, 2]), 2);
  assert.equal(median([4, 1, 2, 3]), 2.5);
  assert.equal(quantile([0, 10], 0.5), 5);
  assert.equal(median([]), null);
});
