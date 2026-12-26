import { Fan, HORIZON_LABELS } from './fan.js';
import { Feed, nowUs } from './live.js';
import { fanFill, loadExample, loadExploratory, loadResults } from './record.js';
import { Robot, gapLine, isBuilt, loadEngine, messageLine } from './robot.js';
import { answerText, ago, dateText, decimalsOf, dollars, plain, price, recordRows, resultName, seconds, signed, unitName } from './ui.js';

const $ = (id) => document.getElementById(id);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
const params = new URLSearchParams(location.search);
const PAIRS_SHOWN = 10;

const app = {
  instruments: [],
  bySymbol: new Map(),
  record: null,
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
  app.record = exploratory ?? example?.record ?? null;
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

  loadResults({ onProgress: (done, total) => renderRecordSection({ state: 'loading', done, total }) }).then((result) => {
    if (result.state === 'ok') app.record = result.record;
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
  $('pair').innerHTML = app.instruments.map((i) => `<option value="${i.symbol}">${i.base} / ${i.quote} (${i.symbol})</option>`).join('');
}

function chooseDefaultPair() {
  const record = app.record;
  let best = 'BTCUSD';
  if (record) {
    const busiest = [...record.symbols].sort((a, b) => record.perPair[b].fills - record.perPair[a].fills);
    if (busiest.length) best = busiest[0];
  }
  const wanted = params.get('pair');
  app.pair = app.bySymbol.has(wanted) ? wanted : best;
  $('pair').value = app.pair;
}

function applyBuilt() {
  for (const [key, ok] of [['leader', app.built.leader], ['brain', app.built.brain], ['january', app.built.january]]) {
    $(`opt-${key}`).disabled = !ok;
    $(`hint-${key}`).textContent = ok ? '' : app.engineOk ? '(not built yet)' : '(needs WebAssembly)';
  }
}

function wireControls() {
  $('pair').addEventListener('change', () => {
    app.pair = $('pair').value;
    start();
  });
  // The leader and the brain are two different robots, so only one can be on.
  for (const [key, other] of [['leader', 'brain'], ['brain', 'leader']]) {
    $(`opt-${key}`).addEventListener('change', () => {
      if ($(`opt-${key}`).checked) $(`opt-${other}`).checked = false;
      start();
    });
  }
  $('opt-january').addEventListener('change', start);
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
  fan.setShowRecord($('show-record').checked);
}

// ---------- one session ----------

const options = () => ({
  strategy: $('opt-brain').checked ? 'brain' : $('opt-leader').checked ? 'leader' : 'plain',
  fees: $('opt-january').checked ? 'january2027' : 'making_is_free',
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
  fan.liveName = 'your fills';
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
  fan.liveName = 'the example';
  app.why = why;
  const rows = (app.example?.session.fills ?? []).filter((f) => f.pair === app.pair && f.kind === 'maker');
  app.playback = { rows, start: app.example?.session.start_us ?? 0, shown: 0, since: performance.now(), speed: 10 };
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

function setRecordBehind() {
  const hide = app.mode === 'example' && app.record?.kind === 'example';
  const rows = hide ? [] : (app.record?.recentFills[app.pair] ?? []);
  fan.setRecord(rows.map((r) => fanFill(r, useLeader())));
}

// ---------- words and numbers ----------

function typicalWait() {
  const p = app.record?.perPair[app.pair];
  return p?.medianWaitS ?? null;
}

const recordName = () => ({ results: 'record', exploratory: 'exploratory record' })[app.record?.kind] ?? 'recorded example';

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
    const sim = app.playback?.rows.length ? `${app.playback.shown} of ${app.playback.rows.length} fills so far` : 'The example holds no fills for this pair';
    return { tone: 'warn', html: `${why} So this is a <strong>computed example</strong>, not live: ten minutes of recorded prices run through the same robot, played ten times faster. ${sim}. ${app.engineOk ? '<button type="button" data-retry>Try the live stream again</button>' : ''}` };
  }
  if (us === 'paused') return { tone: 'warn', html: 'Paused while this tab is in the background. It picks up again when you come back, and the robot treats the missing time as a gap in the feed.' };
  if (us === 'retrying') return { tone: 'warn', html: 'The connection to Binance.US dropped. Trying again. Orders are pulled while the prices are missing.' };
  if (us === 'connecting') return { tone: '', html: `Connecting to the Binance.US price stream. ${app.record ? `The grey lines behind are the ${recordName()}.` : ''}` };
  const waitText = wait !== null ? `In the ${recordName()}, fills on this pair came in bursts, about one burst every ${seconds(wait)} (median gap; fills less than a second apart count as one burst, and a burst can hold several fills).` : 'There is no record for this pair yet, so there is no typical wait. On a quiet pair a fill can take minutes.';
  if (!fills) {
    const late = wait !== null ? Math.max(60, wait * 20) : 90;
    return { tone: elapsed > late ? 'warn' : '', html: elapsed > late ? `No fill for ${seconds(elapsed)}. This is a quiet pair right now. ${waitText} Try a busier pair from the list.` : `Connected. Waiting for the first fill. ${waitText}` };
  }
  const last = app.items.filter(Boolean).at(-1);
  const sinceLast = (nowUs() - last.t_us) / 1000;
  const quiet = wait !== null && sinceLast > Math.max(60000, wait * 20000);
  return { tone: quiet ? 'warn' : '', html: `Your session: ${fills} ${fills === 1 ? 'fill' : 'fills'} in ${seconds(elapsed)}.${quiet ? ` The last one was ${ago(sinceLast)}, which is slow for this pair. ${waitText}` : ''}` };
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
  $('spread').textContent = `Gap between the two sides: ${plain(spreadBp, 2)} basis points`;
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
    'In cents of paper money, after fees, counting what is still held as if sold at once. Fills so far: ' + `${snap.maker_fills}, sell-offs: ${snap.unwind_fills}.`;
}

function renderFills() {
  const rows = app.rows.filter(Boolean).slice(-8).reverse();
  $('fills-empty').hidden = rows.length > 0;
  const instrument = app.bySymbol.get(app.pair);
  const d = decimalsOf(instrument.tick);
  const nowMs = app.mode === 'live' && app.snapshot ? app.snapshot.now_us / 1000 : null;
  $('fills').innerHTML = rows
    .map((r) => {
      const buy = r.side === 'buy';
      const unwind = r.kind === 'unwind';
      const what = unwind ? `${buy ? 'Bought back' : 'Sold off'} ${r.qty} ${instrument.base} at ${price(r.price, d)} to cut risk` : `${buy ? 'Bought' : 'Sold'} ${r.qty} ${instrument.base} at ${price(r.price, d)}`;
      const mo = useLeader() ? r.markout_leader_bp : r.markout_own_bp;
      const after = unwind ? 'Paid the exchange\u2019s fee to do this at once.' : HORIZON_LABELS.map((l, i) => `${l} ${mo[i] === null ? '\u2026' : signed(mo[i])}`).join(' \u00B7 ') + ' bp';
      return `<li><span class="mark ${r.side}" aria-hidden="true"></span><span class="what">${what}${nowMs ? `<span class="ago">${ago(nowMs - r.t_us / 1000)}</span>` : ''}</span><span class="after">${after}</span></li>`;
    })
    .join('');
}

// ---------- the fan's words ----------

function readout() {
  const sums = fan.summary();
  const live = fan.live.length >= 3;
  const who = app.mode === 'example' ? 'the example' : 'your session';
  const record = fan.showRecord && fan.record.length > 0;
  const at = fan.hover ?? 1;
  const phrase = (s, name) => (s.mean === null ? null : `${name} ${signed(s.mean, 2)} bp${s.lo === null ? '' : ` (${signed(s.lo, 2)} to ${signed(s.hi, 2)})`}, ${s.n} fills`);
  const bits = [live ? phrase(sums.live[at], who) : null, record ? phrase(sums.record[at], 'the record') : null].filter(Boolean);
  const lead = fan.hover === null ? `Average ${HORIZON_LABELS[at]} after a fill` : `Average ${HORIZON_LABELS[at]} after a fill`;
  $('fan-readout').textContent = bits.length ? `${lead}: ${bits.join('; ')}.` : fan.live.length ? `Your session has ${fan.live.length} ${fan.live.length === 1 ? 'fill' : 'fills'}; an average needs three.` : '';
}

let summarySince = -Infinity;
function summaryText() {
  const now = performance.now();
  if (now - summarySince < 4000) return;
  summarySince = now;
  const sums = fan.summary();
  const one = (s) => (s[1].mean === null ? 'not available' : `${signed(s[1].mean, 2)} basis points`);
  $('fan-summary').textContent = `Fan chart of price moves after each paper fill, from the fill to five minutes later. Your session: ${fan.live.length} fills, average one second after a fill ${one(sums.live)}. ${fan.record.length ? `Record behind: ${fan.record.length} fills, average ${one(sums.record)}.` : 'No record for this pair.'}`;
}

function fanTable() {
  const sums = fan.summary();
  const cell = (s) => (s.mean === null ? '\u2013' : `${signed(s.mean, 2)}${s.lo === null ? '' : ` (${signed(s.lo, 2)} to ${signed(s.hi, 2)})`}, ${s.n} fills`);
  $('fan-table').tBodies[0].innerHTML = HORIZON_LABELS.map((l, i) => `<tr><th scope="row">${l}</th><td>${cell(sums.live[i])}</td><td>${cell(sums.record[i])}</td></tr>`).join('');
}
document.querySelector('details.data').addEventListener('toggle', fanTable);

// ---------- the record section ----------

function renderRecordSection(result) {
  app.lastResult = result;
  const status = $('record-status');
  const record = app.record;
  const labels = Object.fromEntries(app.instruments.map((i) => [i.symbol, `${i.base}/${i.quote}`]));
  if (result.state === 'loading') {
    status.textContent = result.total ? `Reading the results branch: ${result.done} of ${result.total} session files.` : 'Reading the results branch.';
  } else if (result.state === 'ok') {
    status.textContent = `${record.sessions} sessions on ${record.days.length} ${record.days.length === 1 ? 'day' : 'days'}, from ${dateText(record.first)} to ${dateText(record.last)}. ${record.gapSessions} of them had a gap in the price feed; the longest silence was ${seconds(record.longestSilenceS)}.`;
  } else {
    const why = result.state === 'missing' ? 'The results branch does not exist yet, so the study has recorded nothing.' : 'GitHub could not be reached to read the results.';
    const what = !record
      ? 'not available either'
      : record.kind === 'exploratory'
        ? `the exploratory record: the same robot run over ${record.sessions} stretches of ten minutes of the tape recorded on ${dateText(record.first)}, a public holiday, while the study was being built`
        : `${record.sessions === 1 ? 'one run' : record.sessions + ' runs'} of the robot over ten minutes of recorded prices on ${dateText(record.first)}`;
    status.textContent = `${why} The table below is ${record?.kind === 'exploratory' ? '' : 'an example only: '}${what}. It is not part of the study.`;
  }
  const real = record?.kind === 'results';
  const exploratory = record?.kind === 'exploratory';
  $('result-head').textContent = record ? resultName(record) : 'Result per day';
  $('unit-head').textContent = record ? unitName(record) : 'Days';
  $('record-caption').textContent = real
    ? `Result is in cents of paper money on orders of about 50 dollars. Per pair, over the days recorded. Intervals are 95 % and widened for looking at ${record.looks} pairs at once.`
    : exploratory
      ? `Exploratory, not the study. Cents of paper money on orders of about 50 dollars, per pair, over ${record.sessions} stretches of ten minutes. Intervals are 95 % and widened for looking at ${record.looks} pairs at once, but stretches from one morning share one market, so they are too narrow.`
      : 'Example, not the study. The robot on ten minutes of recorded prices.';
  const shown = app.allPairs ? Infinity : PAIRS_SHOWN;
  $('record-table').tBodies[0].innerHTML = record ? recordRows(record, labels, shown) : '';
  const more = $('more-pairs');
  more.hidden = !record || record.symbols.length <= PAIRS_SHOWN;
  more.textContent = app.allPairs ? `Show only the ${PAIRS_SHOWN} busiest pairs` : `Show all ${record?.symbols.length ?? ''} pairs`;
  const answer = answerText(real || exploratory ? record : null);
  $('answer').textContent = $('record-answer').textContent = answer;
  $('verdict').innerHTML = verdictHtml(real ? record : null);
  const spreadNote = ' The price column runs from the fill price to the mid price, so it starts with the half spread already in hand. On a pair with a wide spread, such as VET/USDT, it is large and positive, and the result column, which also pays for selling off, can still be negative.';
  $('record-notes').textContent = (real
    ? 'Result per day is the sum over a day\u2019s sessions, in cents of paper money, after fees, with open positions counted as if sold at once into the book. Day is the unit for the interval, so a pair needs at least two days before it gets one. Stablecoin-quoted amounts are counted as dollars.'
    : exploratory
      ? 'Result per 10 minutes is in cents of paper money, after fees, with open positions counted as if sold at once. Each stretch is its own session of the robot: plain, strict queue rule, free making. Fills in the fan are a random sample of about 120 per pair. Stablecoin-quoted amounts are counted as dollars.'
      : 'Result is in cents of paper money, after fees, with open positions counted as if sold at once. One run has no days to build an interval from, so the interval column stays empty.') + spreadNote;
}

function verdictHtml(record) {
  if (!record) return '<p><strong>No verdict yet.</strong></p><p>The study has not produced any sessions, so there is nothing to judge.</p>';
  return `<p><strong>No verdict yet.</strong></p><p>The study prints its verdict when it ends on 15 January 2027, with wording fixed in advance. So far it has ${record.days.length} ${record.days.length === 1 ? 'day' : 'days'} of results. This page does not know how many days the rule asks for, so it cannot say how much is missing.</p>`;
}

init();
