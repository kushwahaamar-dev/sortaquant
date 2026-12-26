import { Fan, HORIZON_LABELS, MIN_AVERAGE, ROUGH_BELOW } from './fan.js';
import { Feed, nowUs } from './live.js';
import { fanFill, loadExample, loadExploratory, loadResults, waitFor } from './record.js';
import { Robot, gapLine, isBuilt, loadEngine, messageLine } from './robot.js';
import { PLANNED, markText, schedule, states, stripHtml, stripNote } from './strip.js';
import { ago, cents, dateText, decimalsOf, dollars, mergeParts, plain, practiceAnswer, practiceSub, price, recordRows, seconds, signed, studyAnswer, studyPlain } from './ui.js';

const $ = (id) => document.getElementById(id);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
const params = new URLSearchParams(location.search);
const PAIRS_SHOWN = 10;

const app = {
  instruments: [],
  bySymbol: new Map(),
  record: null,
  summary: null,
  example: null,
  built: { leader: false, brain: false, january: false, touch: false },
  engineOk: false,
  mode: 'idle', // idle | live | example
  pair: null,
  robot: null,
  touch: null,
  feed: null,
  states: { us: 'connecting', com: 'off' },
  rows: [],
  items: [],
  settled: 0,
  startedAt: 0,
  tickAt: 0,
  timer: 0,
  playback: null,
  allPairs: false,
  lastResult: null,
  picked: -1,
  strip: null,
  exploratory: null,
};

const fan = new Fan($('fan'), { reducedMotion, onHover: () => readout() });

// ---------- starting up ----------

async function init() {
  wireTheme();
  const [instruments, example, exploratory] = await Promise.all([
    fetch('data/instruments.json').then((r) => r.json()),
    loadExample().catch(() => null),
    loadExploratory().catch(() => null),
  ]);
  app.instruments = instruments.instruments;
  app.bySymbol = new Map(app.instruments.map((i) => [i.symbol, i]));
  app.example = example;
  app.record = exploratory;
  app.exploratory = exploratory;
  renderRecordSection({ state: 'loading' });

  try {
    if (typeof WebAssembly !== 'object') throw new Error('no WebAssembly');
    await loadEngine();
    app.engineOk = true;
    app.built = {
      leader: isBuilt({ strategy: 'leader' }),
      brain: isBuilt({ strategy: 'brain' }),
      january: isBuilt({ fees: 'january2027' }),
      touch: isBuilt({ queue_rule: 'touch' }),
    };
  } catch {
    app.engineOk = false;
  }
  fillPairs();
  wireControls();
  applyBuilt();
  chooseDefaultPair();
  start();

  loadResults().then((result) => {
    if (result.state === 'ok') {
      app.record = result.record;
      app.summary = result.summary;
    }
    renderRecordSection(result);
    setRecordBehind();
    note();
  });
}

function wireTheme() {
  $('theme').addEventListener('click', () => {
    const dark = getComputedStyle(document.documentElement).colorScheme.startsWith('dark');
    const next = dark ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem('theme', next);
    } catch {
      /* storage may be blocked */
    }
    fan.draw();
  });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => fan.draw());
}

function fillPairs() {
  $('pair').innerHTML = app.instruments.map((i) => `<option value="${i.symbol}">${i.base} / ${i.quote}</option>`).join('');
}

function chooseDefaultPair() {
  const record = app.record;
  let best = 'BTCUSD';
  if (record) {
    const busiest = [...record.pairs].sort((a, b) => b.fills - a.fills);
    if (busiest.length) best = busiest[0].symbol;
  }
  const wanted = params.get('pair');
  app.pair = app.bySymbol.has(wanted) ? wanted : best;
  $('pair').value = app.pair;
}

const STRATEGY_NOTES = {
  plain: '',
  leader: 'It moves an order that the Binance.com price has moved past.',
  brain: 'It stays out of the risky moments it recognises.',
};

function applyBuilt() {
  const missing = app.engineOk ? ' (not built yet)' : ' (needs WebAssembly)';
  for (const [select, value, ok] of [['strategy', 'leader', app.built.leader], ['strategy', 'brain', app.built.brain], ['fees', 'january', app.built.january]]) {
    const option = $(select).querySelector(`option[value="${value}"]`);
    option.disabled = !ok;
    option.textContent = option.textContent.replace(/ \((not built yet|needs WebAssembly)\)$/, '') + (ok ? '' : missing);
  }
  strategyNote();
}

function strategyNote() {
  const unavailable = ['leader', 'brain'].filter((k) => !app.built[k]);
  const missing = unavailable.length ? (app.engineOk ? 'The other robots are not built into this page yet.' : 'The other robots need WebAssembly, which this browser does not have.') : '';
  $('strategy-note').textContent = [STRATEGY_NOTES[$('strategy').value], missing].filter(Boolean).join(' ');
}

function wireControls() {
  $('pair').addEventListener('change', () => {
    app.pair = $('pair').value;
    start();
  });
  $('answer-more').addEventListener('click', () => {
    const open = $('answer').classList.toggle('open');
    $('answer-more').setAttribute('aria-expanded', String(open));
    $('answer-more').textContent = open ? 'Show less' : 'Read the whole sentence';
  });
  $('strategy').addEventListener('change', start);
  $('fees').addEventListener('change', start);
  $('more-pairs').addEventListener('click', () => {
    app.allPairs = !app.allPairs;
    renderRecordSection(app.lastResult ?? { state: 'loading' });
  });
  $('reference').addEventListener('change', () => {
    app.items = [];
    remapItems();
    setRecordBehind();
    pushFan();
  });
  $('show-record').addEventListener('change', () => {
    fan.setShowRecord($('show-record').checked);
    readout();
  });
  $('status').addEventListener('click', (event) => {
    if (event.target.closest('[data-retry]')) {
      app.feed?.retry();
      start();
    }
  });
  const strip = $('strip');
  strip.addEventListener('click', (event) => pick(event.target.closest('.slot[data-index]')));
  strip.addEventListener('focusin', (event) => pick(event.target.closest('.slot[data-index]')));
  strip.addEventListener('pointerover', (event) => {
    if (event.pointerType === 'mouse') pick(event.target.closest('.slot[data-index]'));
  });
  strip.addEventListener('keydown', (event) => {
    const step = { ArrowLeft: -4, ArrowRight: 4, ArrowUp: -1, ArrowDown: 1 }[event.key];
    const here = event.target.closest('.slot[data-index]');
    if (!step || !here) return;
    const target = strip.querySelector(`.slot[data-index="${Number(here.dataset.index) + step}"]`);
    if (!target) return;
    event.preventDefault();
    here.tabIndex = -1;
    target.tabIndex = 0;
    target.focus();
  });
  fan.setShowRecord($('show-record').checked);
}

// ---------- one session ----------

const options = () => ({
  strategy: $('strategy').value,
  fees: $('fees').value === 'january' ? 'january2027' : 'making_is_free',
});

function stop() {
  clearInterval(app.timer);
  app.feed?.stop();
  app.feed = null;
  app.playback = null;
  app.robot?.session.free?.();
  app.touch?.session.free?.();
  app.robot = app.touch = null;
}

function start() {
  stop();
  app.rows = [];
  app.items = [];
  app.settled = 0;
  app.startedAt = performance.now();
  app.states = { us: 'connecting', com: 'off' };
  fan.setLive([]);
  setRecordBehind();
  strategyNote();
  note();
  const instrument = app.bySymbol.get(app.pair);
  if (!app.engineOk || params.get('example') === '1') {
    startExample(app.engineOk ? 'asked' : 'noengine');
    return;
  }
  const opts = options();
  app.robot = new Robot(app.pair, opts);
  app.touch = app.built.touch ? new Robot(app.pair, { ...opts, queue_rule: 'touch' }) : null;
  app.mode = 'live';
  fan.liveName = 'your robot';
  app.states.com = instrument.leader ? 'connecting' : 'off';
  app.feed = new Feed({
    pair: app.pair,
    leader: instrument.leader,
    onLine: (venue, raw, t) => {
      const line = messageLine(t, raw);
      app.robot?.feed(venue, line);
      app.touch?.feed(venue, line);
    },
    onGap: (venue, reason) => {
      const line = gapLine(nowUs(), reason);
      app.robot?.feed(venue, line);
      app.touch?.feed(venue, line);
    },
    onState: (venue, state) => {
      app.states[venue] = state;
      if (venue === 'us' && state === 'blocked') startExample('blocked');
      render();
    },
  });
  app.feed.start();
  app.tickAt = 0;
  app.timer = setInterval(poll, reducedMotion ? 1000 : 250);
  render();
}

function startExample(why) {
  app.feed?.stop();
  app.feed = null;
  clearInterval(app.timer);
  app.mode = 'example';
  fan.liveName = 'the example robot';
  app.why = why;
  const rows = (app.example?.fills ?? []).filter((f) => f.pair === app.pair && f.kind === 'maker');
  app.playback = { rows, start: app.example?.start_us ?? 0, shown: 0, since: performance.now(), speed: 10 };
  app.timer = setInterval(playExample, 250);
  setRecordBehind();
  render();
}

function playExample() {
  const pb = app.playback;
  if (!pb) return;
  const elapsed = ((performance.now() - pb.since) / 1000) * pb.speed * 1e6;
  while (pb.shown < pb.rows.length && pb.rows[pb.shown].t_us - pb.start <= elapsed) {
    app.rows.push(pb.rows[pb.shown]);
    app.items.push({ ...fanFill(pb.rows[pb.shown], useLeader()), born: performance.now() });
    pb.shown += 1;
  }
  pushFan();
  render();
}

const useLeader = () => $('reference').value === 'leader';

function remapItems() {
  app.items = app.rows.map((row) => (row?.kind === 'maker' ? { ...fanFill(row, useLeader()), born: -1e9 } : undefined));
}

function poll() {
  const robot = app.robot;
  if (!robot) return;
  const t = nowUs();
  if (t - app.tickAt >= 1e6) {
    robot.tick(t);
    app.touch?.tick(t);
    app.tickAt = t;
  }
  const fresh = robot.fillsFrom(app.settled);
  let changed = false;
  fresh.forEach((row, k) => {
    const index = app.settled + k;
    const existing = app.rows[index];
    app.rows[index] = row;
    if (row.kind !== 'maker') return;
    const mo = useLeader() ? row.markout_leader_bp : row.markout_own_bp;
    if (!existing) {
      app.items[index] = { side: row.side, mo: [...mo], t_us: row.t_us, born: performance.now() };
      changed = true;
    } else if (app.items[index] && app.items[index].mo.some((v, i) => v !== mo[i])) {
      app.items[index].mo = [...mo];
      changed = true;
    }
  });
  const snap = robot.snapshot();
  while (app.settled < app.rows.length && settledRow(app.rows[app.settled], snap?.now_us ?? t)) app.settled += 1;
  if (changed) pushFan();
  app.snapshot = snap;
  app.touchSnapshot = app.touch?.snapshot() ?? null;
  render();
}

const settledRow = (row, now) => row.markout_own_bp.every((v) => v !== null) || now - row.t_us > 302e6;

function pushFan() {
  fan.setLive(app.items.filter(Boolean));
  readout();
}

const pairLabel = (symbol) => {
  const i = app.bySymbol.get(symbol);
  return i ? `${i.base}/${i.quote}` : symbol;
};

/** Lines drawn behind while the visitor's robot has no trade: the record's sample for the pair, or failing that the recorded example. */
function setRecordBehind() {
  fan.recordName = app.record?.kind === 'results' ? 'the study record' : 'the practice record';
  const rows = app.record?.fills[app.pair] ?? [];
  fan.setRecord(rows.map((r) => fanFill(r, useLeader())));
  const yours = app.mode === 'example' ? 'The example\u2019s will be drawn in blue.' : 'Yours will be drawn in blue.';
  if (rows.length) {
    const from = dateText(app.record.first_us);
    const what = app.record.kind === 'results' ? `trades from the study record, since ${from}` : `trades from the practice record, ten-minute stretches from ${from}`;
    fan.setBackdrop([], `Pale lines: ${what}. ${yours}`);
    return;
  }
  const example = app.example;
  const makers = (example?.fills ?? []).filter((f) => f.kind === 'maker');
  let symbol = app.pair;
  let own = makers.filter((f) => f.pair === symbol);
  if (!own.length && makers.length) {
    const counts = new Map();
    for (const f of makers) counts.set(f.pair, (counts.get(f.pair) ?? 0) + 1);
    symbol = [...counts].sort((a, b) => b[1] - a[1])[0][0];
    own = makers.filter((f) => f.pair === symbol);
  }
  if (!own.length) {
    fan.setBackdrop([], '');
    return;
  }
  const other = symbol === app.pair ? '' : ` on ${pairLabel(symbol)}, the busiest pair there, because this pair has no record`;
  fan.setBackdrop(own.map((r) => fanFill(r, useLeader())), `Pale lines: ten minutes recorded on ${dateText(example.start_us)}${other}. ${yours}`);
}

// ---------- words and numbers ----------

function typicalWait() {
  return waitFor(app.record, app.pair);
}

const recordName = () => ({ results: 'study record', exploratory: 'practice record' })[app.record?.kind] ?? 'recorded example';

function statusText() {
  const wait = typicalWait();
  const us = app.states.us;
  const fills = app.items.filter(Boolean).length;
  const elapsed = (performance.now() - app.startedAt) / 1000;
  if (app.mode === 'example') {
    const why = {
      blocked: 'Binance.US could not be reached from this browser. It may be blocked in your country, or by an extension or network setting.',
      noengine: 'This browser cannot run WebAssembly, which the robot needs.',
      asked: 'You asked for the example.',
    }[app.why];
    const sim = app.playback?.rows.length ? `${app.playback.shown} of ${app.playback.rows.length} trades so far` : 'The example holds no trades for this pair';
    return { tone: 'warn', html: `${why} So this is a <strong>computed example</strong>, not live: ten minutes of recorded prices run through the same robot, played ten times faster. ${sim}. ${app.engineOk ? '<button type="button" data-retry>Try the live stream again</button>' : ''}` };
  }
  if (us === 'paused') return { tone: 'warn', html: 'Paused while this tab is in the background. It picks up again when you come back, and the robot treats the missing time as a gap in the feed.' };
  if (us === 'retrying') return { tone: 'warn', html: 'The connection to Binance.US dropped. Trying again. Orders are pulled while the prices are missing.' };
  if (us === 'connecting') return { tone: '', html: `Connecting to the Binance.US price stream. ${app.record ? `The grey lines behind are the ${recordName()}.` : ''}` };
  const waitText = wait !== null ? `In the ${recordName()}, trades on this pair came in bursts, about one burst every ${seconds(wait)} (median gap; trades less than a second apart count as one burst).` : 'There is no record for this pair yet, so there is no typical wait. On a quiet pair a trade can take minutes.';
  if (!fills) {
    const late = wait !== null ? Math.max(60, wait * 20) : 90;
    return { tone: elapsed > late ? 'warn' : '', html: elapsed > late ? `No trade for ${seconds(elapsed)}. This is a quiet pair right now. ${waitText} Try a busier pair from the list.` : `Connected. Waiting for the first trade. ${waitText}` };
  }
  const last = app.items.filter(Boolean).at(-1);
  const sinceLast = (nowUs() - last.t_us) / 1000;
  const quiet = wait !== null && sinceLast > Math.max(60000, wait * 20000);
  return { tone: quiet ? 'warn' : '', html: `Your session: ${fills} ${fills === 1 ? 'trade' : 'trades'} in ${seconds(elapsed)}.${quiet ? ` The last one was ${ago(sinceLast)}, which is slow for this pair. ${waitText}` : ''}` };
}

function robotSentence() {
  if (app.mode === 'example') return 'The robot is not running. The page is replaying an example, so there is nothing live to describe.';
  const us = app.states.us;
  if (us === 'paused') return 'Paused while this tab is hidden.';
  if (us === 'connecting') return 'Connecting to the exchange.';
  if (us === 'retrying') return 'The price feed dropped, so the robot has no orders out until it is back.';
  return app.snapshot?.sentence ?? 'Waiting for the first prices of this pair.';
}

function render() {
  const status = statusText();
  const el = $('status');
  el.dataset.tone = status.tone;
  if (el.dataset.html !== status.html) {
    el.dataset.html = status.html;
    el.innerHTML = status.html;
  }
  $('sentence').textContent = robotSentence();
  renderBook();
  renderAccount();
  renderFills();
  note();
  summaryText();
  if ($('fan-table').closest('details').open) fanTable();
}

function note() {
  const i = app.bySymbol.get(app.pair);
  if (!i) return;
  const leader = i.leader ? `Its leader on Binance.com is ${i.leader}.` : 'It has no leader on Binance.com.';
  const states = app.states.com === 'blocked' ? ' The leader\u2019s price could not be reached from here.' : '';
  $('pair-note').textContent = `${leader}${states} Fee group from 15 January: ${{ bitcoin: 'Bitcoin', major: 'major coin', other: 'other', stablecoin: 'stablecoin' }[i.fee_class]}.`;
}

function renderBook() {
  const snap = app.mode === 'live' ? app.snapshot : null;
  const instrument = app.bySymbol.get(app.pair);
  const d = decimalsOf(instrument.tick);
  const draw = (levels, own) => {
    const biggest = Math.max(1e-9, ...levels.map((l) => Number(l.qty) * Number(l.px)));
    return levels
      .map((l) => `<li${own && own.px === l.px ? ' class="mine"' : ''}><span class="px">${price(l.px, d)}</span><span class="bar" style="--w:${Math.max(2, (100 * Number(l.qty) * Number(l.px)) / biggest)}%"></span><span class="usd">${dollars(Number(l.qty) * Number(l.px))}</span></li>`)
      .join('');
  };
  if (!snap || !snap.bids.length || !snap.asks.length) {
    $('asks').innerHTML = $('bids').innerHTML = '';
    $('spread').textContent = app.mode === 'live' ? 'Waiting for prices.' : 'No live book while the example plays.';
    return;
  }
  $('asks').innerHTML = draw([...snap.asks].reverse(), snap.ask_order);
  $('bids').innerHTML = draw(snap.bids, snap.bid_order);
  const spreadBp = ((Number(snap.asks[0].px) - Number(snap.bids[0].px)) / ((Number(snap.asks[0].px) + Number(snap.bids[0].px)) / 2)) * 1e4;
  $('spread').textContent = `Gap between the two sides: ${plain(spreadBp, 2)} cents per 100 dollars`;
}

function queueText(order, instrument) {
  if (!order) return 'No order out.';
  const d = decimalsOf(instrument.tick);
  const ahead = Number(order.ahead) * Number(order.px);
  const where = !order.live ? 'On its way to the exchange.' : ahead < 0.5 ? 'At the front of the line.' : `Somewhere between the front of the line and behind about ${dollars(ahead)} of other people\u2019s orders.`;
  return `${dollars(Number(order.qty) * Number(order.px))} at ${price(order.px, d)}. ${where}`;
}

function renderAccount() {
  const snap = app.mode === 'live' ? app.snapshot : null;
  const instrument = app.bySymbol.get(app.pair);
  const mark = (side) => `<span class="mark ${side}" aria-hidden="true"></span>`;
  if (!snap) {
    $('quotes').innerHTML = `<div><dt>${mark('buy')}Buy order</dt><dd>No order out.</dd></div><div><dt>${mark('sell')}Sell order</dt><dd>No order out.</dd></div>`;
    $('holding').textContent = 'nothing';
    $('result').textContent = '0.0 \u00A2';
    $('result-note').textContent = '';
    return;
  }
  $('quotes').innerHTML = `<div><dt>${mark('buy')}Buy order</dt><dd>${queueText(snap.bid_order, instrument)}</dd></div><div><dt>${mark('sell')}Sell order</dt><dd>${queueText(snap.ask_order, instrument)}</dd></div>`;
  const mid = snap.bids.length && snap.asks.length ? (Number(snap.bids[0].px) + Number(snap.asks[0].px)) / 2 : 0;
  const position = Number(snap.position);
  const amount = `${plain(Math.abs(position), 6).replace(/\.?0+$/, '')} ${instrument.base}, about ${dollars(position * mid)}`;
  $('holding').textContent = position === 0 ? 'nothing' : position > 0 ? amount : `owes ${amount} (it has sold more than it bought)`;
  const strict = Number(snap.net_quote) * 100;
  const touch = app.touchSnapshot ? Number(app.touchSnapshot.net_quote) * 100 : null;
  const parts = [`${signed(strict)} \u00A2`];
  $('result').innerHTML = touch === null ? `<span class="result-big">${parts[0]}</span>` : `<span class="result-big">${signed(Math.min(strict, touch))} \u00A2 to ${signed(Math.max(strict, touch))} \u00A2</span>`;
  $('result-note').textContent =
    (touch === null ? 'This is the strict rule, the cautious end of the range. The touch rule, which gives the best case, is not built into the engine yet. ' : 'Strict rule at one end, touch rule at the other. ') +
    'In cents of paper money, after fees, counting what is still held as if sold at once. Trades so far: ' + `${snap.maker_fills}, sell-offs: ${snap.unwind_fills}.`;
}

function renderFills() {
  const rows = mergeParts(app.rows.filter(Boolean)).slice(-8).reverse();
  $('fills-empty').hidden = rows.length > 0;
  const instrument = app.bySymbol.get(app.pair);
  const d = decimalsOf(instrument.tick);
  const nowMs = app.mode === 'live' && app.snapshot ? app.snapshot.now_us / 1000 : null;
  $('fills').innerHTML = rows
    .map((r) => {
      const buy = r.side === 'buy';
      const unwind = r.kind === 'unwind';
      const qty = `${plain(r.total, r.digits)} ${instrument.base}${r.parts > 1 ? ` in ${r.parts} pieces` : ''}`;
      const what = unwind ? `${buy ? 'Bought back' : 'Sold off'} ${qty} at ${price(r.price, d)} to cut risk` : `${buy ? 'Bought' : 'Sold'} ${qty} at ${price(r.price, d)}`;
      const mo = useLeader() ? r.markout_leader_bp : r.markout_own_bp;
      const known = HORIZON_LABELS.filter((_, i) => mo[i] !== null).map((l) => `${l} ${signed(mo[HORIZON_LABELS.indexOf(l)])}`);
      const waiting = HORIZON_LABELS.filter((_, i) => mo[i] === null);
      const after = unwind ? 'Paid the exchange\u2019s fee to do this at once.' : `${known.length ? `Price moved ${known.join(' \u00B7 ')} cents per 100 dollars` : 'Price not read yet'}${waiting.length && known.length ? `, still to come: ${waiting.join(', ')}` : ''}`;
      return `<li><span class="mark ${r.side}" aria-hidden="true"></span><span class="what">${what}${nowMs ? `<span class="ago">${ago(nowMs - r.t_us / 1000)}</span>` : ''}</span><span class="after">${after}</span></li>`;
    })
    .join('');
}

// ---------- the chart's words ----------

function readout() {
  const sums = fan.summary();
  const live = fan.live.length >= MIN_AVERAGE;
  const who = app.mode === 'example' ? 'the example' : 'your session';
  const record = fan.showRecord && fan.record.length > 0;
  const at = fan.hover ?? 1;
  const phrase = (s, name) => {
    if (s.mean === null) return null;
    if (s.n < MIN_AVERAGE) return `${name}: only ${s.n} ${s.n === 1 ? 'trade has' : 'trades have'} reached this moment, too few for an average`;
    const rough = s.n < ROUGH_BELOW ? ', rough' : '';
    return `${name} ${signed(s.mean, 2)} cents per 100 dollars (${signed(s.lo, 2)} to ${signed(s.hi, 2)}, too narrow because trades overlap${rough}), ${s.n} trades`;
  };
  const bits = [live ? phrase(sums.live[at], who) : null, record ? phrase(sums.record[at], `the sample of ${fan.record.length} recorded trades`) : null].filter(Boolean);
  const lead = `Average ${HORIZON_LABELS[at]} after a trade`;
  const waiting = fan.live.length && !live ? `Your session has ${fan.live.length} ${fan.live.length === 1 ? 'trade' : 'trades'}; its average is drawn from ten.` : '';
  $('fan-readout').textContent = [bits.length ? `${lead}: ${bits.join('; ')}.` : '', waiting].filter(Boolean).join(' ');
}

let summarySince = -Infinity;
function summaryText() {
  const now = performance.now();
  if (now - summarySince < 4000) return;
  summarySince = now;
  const sums = fan.summary();
  const pale = fan.live.length === 0 && fan.showRecord && fan.note ? `${fan.note} ` : '';
  const one = (s) => (s[1].mean === null ? 'not available' : `${signed(s[1].mean, 2)} cents per 100 dollars`);
  $('fan-summary').textContent = `${pale}Fan chart of price moves after each paper trade, from the trade to five minutes later. Your session: ${fan.live.length} trades, average one second after a trade ${one(sums.live)}. ${fan.record.length ? `Record behind: ${fan.record.length} trades, average ${one(sums.record)}.` : 'No record for this pair.'}`;
}

function fanTable() {
  const sums = fan.summary();
  const cell = (s) => (s.mean === null ? '\u2013' : `${signed(s.mean, 2)}${s.lo === null ? '' : ` (${signed(s.lo, 2)} to ${signed(s.hi, 2)})`}, ${s.n} trades`);
  $('fan-table').tBodies[0].innerHTML = HORIZON_LABELS.map((l, i) => `<tr><th scope="row">${l}</th><td>${cell(sums.live[i])}</td><td>${cell(sums.record[i])}</td></tr>`).join('');
}
document.querySelector('details.data').addEventListener('toggle', fanTable);

// ---------- the record section ----------

function renderAnswer() {
  const answer = $('answer');
  const sub = $('answer-sub');
  const inCount = app.summary?.sessions ?? 0;
  const parts = (...classes) => {
    answer.replaceChildren(...classes.map((c) => Object.assign(document.createElement('span'), { className: c })));
    return [...answer.children];
  };
  const study = studyAnswer(app.summary);
  $('answer-more').hidden = !study;
  if (study) {
    answer.className = 'answer study';
    const [lead, plainText, fixed] = parts('lead', 'plain', 'fixed');
    lead.textContent = study.lead;
    plainText.textContent = study.plain;
    fixed.innerHTML = '<span class="intro"></span> <span class="said"></span>';
    fixed.firstChild.textContent = 'The sentence fixed before the study began:';
    fixed.lastChild.textContent = study.sentence;
    sub.textContent = `${inCount} of ${PLANNED} sessions are in, and the final verdict comes on 15 January 2027.`;
    return;
  }
  const practice = practiceAnswer(app.record?.kind === 'exploratory' ? app.record : app.exploratory);
  answer.className = 'answer';
  if (!practice) {
    answer.textContent = 'There is no record to read yet.';
    sub.textContent = '';
    return;
  }
  const [lead, rest] = parts('lead', 'rest');
  lead.textContent = practice.lead;
  rest.textContent = ` ${practice.rest}`;
  sub.textContent = practiceSub(inCount, PLANNED);
}

function renderStrip(result) {
  const record = result.state === 'ok' ? app.record : null;
  const slots = schedule(record?.first_us ?? null);
  const nowUs = Date.now() * 1000;
  const marks = states(slots, { nowUs, lastUs: record ? record.last_us : null });
  const roving = Math.max(0, marks.indexOf('waiting') < 0 ? marks.indexOf('ahead') : marks.indexOf('waiting'));
  app.strip = { slots, marks };
  $('strip').innerHTML = stripHtml(slots, marks, { picked: app.picked, roving });
  const due = marks.filter((m) => m !== 'ahead').length;
  const note = record ? stripNote({ summary: app.summary, planned: PLANNED, due }) : result.state === 'unreachable' ? 'GitHub could not be reached, so the marks show only the schedule.' : 'No session has reached the record yet. The marks show the schedule.';
  $('strip-note').textContent = note;
}

function pick(button) {
  if (!button || !app.strip) return;
  const index = Number(button.dataset.index);
  const readout = $('strip-readout');
  readout.innerHTML = markText(app.strip.slots[index], app.strip.marks[index]);
  for (const el of $('strip').querySelectorAll('.slot.picked')) el.classList.remove('picked');
  button.classList.add('picked');
  app.picked = index;
}

function renderRecordSection(result) {
  app.lastResult = result;
  const status = $('record-status');
  const record = app.record;
  const labels = Object.fromEntries(app.instruments.map((i) => [i.symbol, `${i.base}/${i.quote}`]));
  const real = record?.kind === 'results';
  const exploratory = record?.kind === 'exploratory';
  const unit = real ? 'day' : 'stretch';
  const unitPlural = real ? 'days' : 'stretches';
  if (result.state === 'loading') {
    status.textContent = 'Reading the results branch.';
  } else if (result.state === 'ok') {
    status.textContent = `${record.sessions} sessions on ${record.units} ${record.units === 1 ? 'day' : 'days'}, from ${dateText(record.first_us)} to ${dateText(record.last_us)}. ${record.gap_sessions} of them had a gap in the price feed; the longest silence was ${seconds(record.longest_silence_s)}.`;
  } else {
    const why = result.state === 'missing' ? 'The study has started and its first session is not in yet.' : 'GitHub could not be reached to read the results.';
    const what = exploratory
      ? `the practice record: the same robot on ${record.sessions} stretches of ten minutes of the tape recorded from ${dateText(record.first_us)}, over a public holiday, while the study was being built`
      : 'not available either';
    status.textContent = `${why} The table below is ${what}. It is not part of the study.`;
  }
  $('record-caption').textContent = real
    ? `Result is in cents per 100 dollars of the money traded, after fees and after selling off what the robot held, over ${record.units} ${unitPlural}. Intervals are 95% and widened for looking at every pair at once.`
    : exploratory
      ? `Practice, not the study. Cents per 100 dollars of the money traded, per pair, over ${record.units} stretches of ten minutes, with the same interval and the same words as the study. Stretches from one holiday share one market, so the intervals are too narrow.`
      : '';
  const shown = app.allPairs ? Infinity : PAIRS_SHOWN;
  $('record-table').tBodies[0].innerHTML = record ? recordRows(record, labels, shown, unit) : '';
  const more = $('more-pairs');
  more.hidden = !record || record.pairs.length <= PAIRS_SHOWN;
  more.textContent = app.allPairs ? `Show only the ${PAIRS_SHOWN} busiest pairs` : `Show all ${record?.pairs.length ?? ''} pairs`;
  renderAnswer();
  renderStrip(result);
  const spreadNote = ' The price column runs from the trade price to the mid price, so it starts with the half spread already in hand. On a pair with a wide spread it is large and positive, and the result column, which also pays for selling off, can still be negative.';
  $('record-notes').textContent = `Trades are the pieces that used up the robot\u2019s orders; a burst is the trades of one pair and side less than a millisecond apart, which come from one trade on the exchange. Stablecoin-quoted amounts are counted as dollars.${spreadNote}`;
}

init();
setInterval(() => app.lastResult && renderStrip(app.lastResult), 300_000);
