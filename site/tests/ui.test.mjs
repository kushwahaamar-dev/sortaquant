import assert from 'node:assert/strict';
import test from 'node:test';
import { answerText, mergeParts } from '../js/ui.js';

const row = (over) => ({ side: 'buy', kind: 'maker', price: '100.00', qty: '0.001', t_us: 5_000_000, ...over });

test('parts of one trade become one row with their total', () => {
  const rows = mergeParts([row({}), row({ qty: '0.0025', t_us: 5_000_300 }), row({ qty: '0.002', t_us: 5_000_900 })]);
  assert.equal(rows.length, 1);
  assert.equal(rows[0].parts, 3);
  assert.ok(Math.abs(rows[0].total - 0.0055) < 1e-12);
  assert.equal(rows[0].digits, 4);
});

test('a different side, price, kind or a pause of a second keeps rows apart', () => {
  const base = row({});
  assert.equal(mergeParts([base, row({ side: 'sell' })]).length, 2);
  assert.equal(mergeParts([base, row({ price: '100.01' })]).length, 2);
  assert.equal(mergeParts([base, row({ kind: 'unwind' })]).length, 2);
  assert.equal(mergeParts([base, row({ t_us: 6_100_000 })]).length, 2);
});

test('the one-line answer repeats the record and names it', () => {
  const record = { kind: 'exploratory', sessions: 12, units: 12, all: { estimate: { bp: -2.5, lo: -3.1, hi: -1.9 } } };
  const text = answerText(record);
  assert.match(text, /lost money/);
  assert.match(text, /−2\.50 basis points/);
  assert.match(text, /Exploratory, not the study/);
  assert.equal(answerText(null), '');
});
