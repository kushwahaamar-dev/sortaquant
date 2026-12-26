// The page's engine (the wasm build, driven by the page's own robot.js) must write the same fills as the native engine.
// Needs: scripts/build_site.sh, and the tape from `uv run python site/tests/make_tape.py TAPE.json` (path in SQ_TAPE).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { Robot, loadEngine, messageLine, gapLine, withTicks } from '../js/robot.js';

const tape = JSON.parse(readFileSync(process.env.SQ_TAPE, 'utf8'));
const wasm = readFileSync(new URL('../pkg/web_bg.wasm', import.meta.url));

const readLine = (venue, line) => {
  const ns = BigInt(/"r":\s*(\d+)/.exec(line)[1]);
  return { venue, line, us: Number(ns / 1000n) };
};

// Both venues in receive order; at equal times the Binance.US line goes first, as in the engine's own merge.
function merged() {
  const items = [...tape.us.map((l) => readLine('us', l)), ...tape.com.map((l) => readLine('com', l))];
  return items.map((item, i) => ({ item, i })).sort((a, b) => a.item.us - b.item.us || a.i - b.i).map((x) => x.item);
}


test('the page engine gives the native fills on a generated tape', async () => {
  await loadEngine(wasm);
  const robot = new Robot(JSON.parse(tape.config).pairs, {}, 'web-test');
  for (const step of withTicks(merged())) {
    if (step.tick !== undefined) robot.tick(step.tick);
    else robot.feed(step.venue, step.line);
  }
  const web = robot.finish();
  const native = tape.native;
  assert.ok(native.fills.length > 50, `the tape should give fills, got ${native.fills.length}`);
  assert.equal(robot.badLines, 0);
  assert.deepEqual(web.fills, native.fills);
  assert.deepEqual(web.pairs, native.pairs);
  assert.deepEqual(web.minutes, native.minutes);
});

test('snapshots and fills_from read the same state the result file ends with', async () => {
  await loadEngine(wasm);
  const robot = new Robot('BTCUSD', {});
  let seen = [];
  let last = null;
  for (const step of withTicks(merged())) {
    if (step.tick !== undefined) robot.tick(step.tick);
    else if (/btcusd@|"gap"/.test(step.line) || step.venue === 'com') robot.feed(step.venue, step.line);
    last = robot.snapshot();
  }
  // Unwinds that fell due after the last message of their pair are settled by the next tick, which the page sends
  // every second. The tape ends without one, so one second is added.
  robot.tick(merged().at(-1).us + 1_000_000);
  seen = robot.fillsFrom(0);
  const beyond = robot.fillsFrom(10 ** 9);
  const result = robot.finish();
  // finish() settles markouts that were still waiting, so only the ones already filled in must agree.
  assert.equal(seen.length, result.fills.length);
  const settled = (row, ref) => row.map((v, i) => (v === null ? ref[i] : v));
  for (const [i, row] of seen.entries()) {
    const ref = result.fills[i];
    assert.deepEqual(
      { ...row, markout_own_bp: settled(row.markout_own_bp, ref.markout_own_bp), markout_leader_bp: settled(row.markout_leader_bp, ref.markout_leader_bp) },
      ref,
    );
  }
  assert.equal(last.maker_fills, result.pairs[0].maker_fills);
  assert.equal(last.symbol, 'BTCUSD');
  assert.equal(beyond.length, 0);
});

test('wire helpers write the recorder format', () => {
  assert.equal(messageLine(5, '{"stream":"a","data":{}}'), '{"r":5000,"m":{"stream":"a","data":{}}}');
  assert.equal(gapLine(5, 'closed'), '{"r":5000,"gap":"closed"}');
});
