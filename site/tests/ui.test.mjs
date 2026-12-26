import assert from 'node:assert/strict';
import test from 'node:test';
import { PLANNED, markText, schedule, states, stripNote } from '../js/strip.js';
import { mergeParts, practiceAnswer, practiceSub, studyAnswer, studyPlain } from '../js/ui.js';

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

test('the practice answer says what the practice record says, in cents per 100 dollars', () => {
  const record = { kind: 'exploratory', sessions: 123, units: 123, all: { estimate: { bp: -2.44, lo: -2.71, hi: -2.18 } } };
  const a = practiceAnswer(record);
  assert.equal(a.lead, 'So far, no.');
  assert.equal(a.rest, 'In 20.5 recorded hours the robot lost 2.4 cents on every 100 dollars it traded.');
  assert.equal(practiceAnswer(null), null);
  assert.match(practiceSub(7, PLANNED), /^That was practice.*7 of 80 sessions are in\.$/);
});

test('a practice estimate that includes zero is called too close to call', () => {
  const a = practiceAnswer({ sessions: 12, all: { estimate: { bp: 0.3, lo: -0.4, hi: 1.0 } } });
  assert.equal(a.lead, 'So far, it is too close to call.');
});

test('the study speaks only from two days on, plain words first and its sentence untouched', () => {
  const text = 'Can\'t tell. Over 3 days the plain maker made +0.36 basis points of the money it traded.';
  const summary = { days: 3, verdict: 'cant_tell', verdict_text: text, pooled: { bp: 0.362, lo: -0.241, hi: 0.965 } };
  assert.equal(studyAnswer({ ...summary, days: 1 }), null);
  const a = studyAnswer(summary);
  assert.equal(a.sentence, text);
  assert.equal(a.lead, 'So far, can\u2019t tell.');
  assert.equal(a.plain, 'On every 100 dollars it traded, the robot made 0.36 cents on average. The range runs from losing 0.24 cents to making 0.97 cents.');
  assert.equal(studyAnswer({ ...summary, verdict: 'no' }).lead, 'So far, no.');
  assert.match(studyPlain({ pooled: { bp: -2.4, lo: -3.1, hi: -1.7 } }), /robot lost 2\.4 cents on average\. The range runs from losing 3\.1 cents to losing 1\.7 cents\./);
});

test('the schedule has 80 sessions, four a day, and takes an earlier recorded one as well', () => {
  const slots = schedule();
  assert.equal(slots.length, PLANNED);
  assert.equal(new Date(slots[0] / 1000).toISOString(), '2026-12-26T15:07:00.000Z');
  assert.equal(new Date(slots.at(-1) / 1000).toISOString(), '2027-01-15T09:07:00.000Z');
  const early = Date.UTC(2026, 11, 26, 9, 7, 40) * 1000;
  assert.equal(schedule(early).length, PLANNED + 1);
  assert.equal(new Date(schedule(early)[0] / 1000).toISOString(), '2026-12-26T09:07:00.000Z');
  assert.equal(schedule(Date.UTC(2026, 11, 26, 12, 0) * 1000).length, PLANNED);
});

test('a mark is in the record, waiting for it, or ahead, by the clock and the record', () => {
  const slots = schedule();
  const lastUs = slots[3] + 3_000_000_000;
  const now = slots[5] + 60_000_000;
  const marks = states(slots, { nowUs: now, lastUs });
  assert.deepEqual(marks.slice(0, 7), ['in', 'in', 'in', 'in', 'waiting', 'waiting', 'ahead']);
  assert.ok(states(slots, { nowUs: 0, lastUs: null }).every((m) => m === 'ahead'));
});

test('the note under the strip counts what is in, dropped and missing, and invents nothing', () => {
  const summary = { sessions: 6, sessions_counted: 4, sessions_dropped: { 'too short': 1, 'no fills': 1 }, failures: [{}] };
  const text = stripNote({ summary, planned: 80, due: 9 });
  assert.match(text, /4 of 80 sessions are in and count/);
  assert.match(text, /2 were dropped.*1 for too short, 1 for no fills/);
  assert.match(text, /1 session failed/);
  assert.match(text, /2 sessions that were due have no file yet/);
  assert.equal(stripNote({ summary: null, planned: 80, due: 0 }), '');
});

test('hovering a mark names the time and links the day on GitHub, only for marks that have run', () => {
  const start = Date.UTC(2026, 11, 27, 3, 7) * 1000;
  assert.match(markText(start, 'in'), /Sun 27 December, 03:07 UTC: inside the record.*results\/sessions\/2026\/12\/27/);
  assert.doesNotMatch(markText(start, 'ahead'), /href/);
});
