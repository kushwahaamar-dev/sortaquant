// Turning numbers into the words and rows the page shows. No state lives here.

export const MINUS = '\u2212';

export function signed(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(value)) return '\u2013';
  const text = Math.abs(value).toFixed(digits);
  const zero = Number(text) === 0;
  return `${zero ? '' : value < 0 ? MINUS : '+'}${text}`;
}

export function plain(value, digits = 1) {
  return Number(value).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function decimalsOf(tick) {
  const [, frac = ''] = String(tick).split('.');
  return frac.replace(/0+$/, '').length;
}

export function price(value, decimals) {
  return plain(value, decimals);
}

export function dollars(value) {
  const n = Math.abs(Number(value));
  if (n >= 10000) return `$${plain(n / 1000, 0)}k`;
  if (n >= 100) return `$${plain(n, 0)}`;
  return `$${plain(n, 2)}`;
}

export function seconds(s) {
  if (s === null || s === undefined) return '\u2013';
  if (s < 10) return `${plain(s, 1)} s`;
  if (s < 120) return `${plain(s, 0)} s`;
  return `${plain(s / 60, 1)} min`;
}

export function ago(ms) {
  if (ms < 1500) return 'just now';
  return `${seconds(ms / 1000)} ago`;
}

export function interval(m, digits, unit) {
  if (m.mean === null) return `<td class="num">\u2013</td>`;
  const range = m.lo === null ? '<small class="range">no interval yet</small>' : `<small class="range">${signed(m.lo, digits)} to ${signed(m.hi, digits)}</small>`;
  return `<td class="num"><span class="v">${signed(m.mean, digits)} ${unit}</span>${range}</td>`;
}

export const dateText = (us) =>
  new Date(us / 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });

const CALL = { yes: 'Yes', no: 'No', cant_tell: 'Can\u2019t tell', 'too thin': 'Too few days to test', 'no fills': 'No trades' };

/** A figure in cents per 100 dollars. One basis point is exactly that, so the files' numbers are used as they are. */
export const cents = (value, digits = 2) => `${signed(value, digits)} \u00A2`;

function result(p) {
  const e = p.estimate;
  if (!e) return '<td class="num" data-label="Result" data-field="net">\u2013</td>';
  return `<td class="num" data-label="Result, cents per 100 dollars" data-field="net"><span class="v">${cents(e.bp)}</span><small class="range">${signed(e.lo, 2)} to ${signed(e.hi, 2)}</small></td>`;
}

/**
 * The verdict column. A pair with too little data says how little here, and its result cell stays empty. Until there are
 * two days to compare, the study's file says "no fills" for every pair, also for the ones that traded.
 */
function call(p, unit) {
  const verdict = p.result === 'no fills' && p.fills > 0 ? 'too thin' : p.result;
  const days = p.active_units ? `<small class="range">traded on ${p.active_units} ${p.active_units === 1 ? unit : `${unit}s`} only</small>` : '';
  return `<td class="num" data-label="Earns money?" data-field="call">${CALL[verdict]}${verdict === 'too thin' ? days : ''}</td>`;
}

/** What the record holds, as the line above the table. */
export function recordLine(record) {
  const { sessions, units, gap_sessions: gaps } = record;
  const from = dateText(record.first_us);
  const when = units === 1 ? `on ${from}` : `on ${units} days, from ${from} to ${dateText(record.last_us)}`;
  const which = sessions === 1 ? 'The price feed had' : `${gaps} of them had`;
  const feed = gaps
    ? `${which} ${sessions === 1 ? 'a gap in it' : 'a gap in the price feed'}; the longest silence was ${seconds(record.longest_silence_s)}.`
    : 'The price feed had no gaps.';
  return `${sessions} ${sessions === 1 ? 'session' : 'sessions'} ${when}. ${feed}`;
}

/** The caption of the study's table. */
export function recordCaption(units) {
  const what = 'Result is in cents per 100 dollars of the money traded, after fees and after selling off what the robot held';
  if (units < 2) return `${what}. It takes at least two days of sessions to work one out, so that column is still empty.`;
  return `${what}, over ${units} days. Intervals are 95% and widened for looking at every pair at once.`;
}

/** The rows of the table of pairs: every pair of the record, busiest first, with the totals row on top. */
export function recordRows(record, labels, limit = Infinity, unit = 'day') {
  const rows = [];
  const all = record.all;
  const total = all.estimate ? result({ estimate: all.estimate }) : '<td class="num" data-label="Result" data-field="net">\u2013</td>';
  rows.push(`<tr class="all"><th scope="row">All pairs together</th>
    <td class="num" data-label="Trades" data-field="fills">${plain(all.fills, 0)}<small class="range">${plain(all.bursts, 0)} bursts</small></td>
    <td class="num" data-label="Time between bursts">\u2013</td>
    <td class="num" data-label="Price 1 s after a trade">\u2013</td>
    ${total}
    ${call(all, unit)}</tr>`);
  const sorted = [...record.pairs].sort((a, b) => b.fills - a.fills);
  for (const p of sorted.slice(0, limit)) {
    const price1 = p.mo1_bp === null ? '\u2013' : cents(p.mo1_bp, 1);
    rows.push(`<tr data-pair="${p.symbol}"><th scope="row">${labels[p.symbol] ?? p.symbol}</th>
      <td class="num" data-label="Trades" data-field="fills">${plain(p.fills, 0)}<small class="range">${plain(p.bursts, 0)} bursts</small></td>
      <td class="num" data-label="Time between bursts" data-field="wait">${seconds(p.wait_s)}</td>
      <td class="num" data-label="Price 1 s after a trade" data-field="mo1">${price1}</td>
      ${result(p)}
      ${call(p, unit)}</tr>`);
  }
  return rows.join('\n');
}

const centsWord = (n) => {
  const x = Math.abs(n);
  const text = plain(x, x < 1 ? 2 : 1);
  return `${text} ${Number(text) === 1 ? 'cent' : 'cents'}`;
};

const verdictWord = (e) => (e.hi < 0 ? 'no' : e.lo > 0 ? 'yes' : 'can\u2019t tell');

/** The practice record's answer: what the exploratory record says, in plain words, from its own estimate. */
export function practiceAnswer(record) {
  const e = record?.all?.estimate;
  if (!record || !e) return null;
  const hours = plain((record.sessions * 10) / 60, 1);
  const what = e.hi < 0 ? `the robot lost ${centsWord(e.bp)}` : e.lo > 0 ? `the robot made ${centsWord(e.bp)}` : `the robot made ${e.bp < 0 ? 'minus ' : ''}${centsWord(e.bp)}, which is too close to zero to call`;
  const lead = { no: 'So far, no.', yes: 'So far, yes.', 'can\u2019t tell': 'So far, it is too close to call.' }[verdictWord(e)];
  return { lead, rest: `In ${hours} recorded hours ${what} on every 100 dollars it traded.` };
}

/**
 * The study's answer once it has two days: a plain lead from its verdict word, the pooled estimate in plain words,
 * and the study's own sentence, untouched. Null before that.
 */
export function studyAnswer(summary) {
  if (!summary || !summary.days || summary.days < 2 || !summary.verdict_text) return null;
  const lead = { no: 'So far, no.', yes: 'So far, yes.' }[summary.verdict] ?? 'So far, can\u2019t tell.';
  return { lead, plain: studyPlain(summary), sentence: summary.verdict_text };
}

/** The pooled estimate in plain words, in cents per 100 dollars. */
export function studyPlain(summary) {
  const p = summary?.pooled;
  if (!p) return '';
  const side = (v) => `${v < 0 ? 'losing' : 'making'} ${centsWord(v)}`;
  const word = p.bp < 0 ? 'lost' : 'made';
  return `On every 100 dollars it traded, the robot ${word} ${centsWord(p.bp)} on average. The range runs from ${side(p.lo)} to ${side(p.hi)}.`;
}

/** What is in the record so far, for the line under the answer. */
export function practiceSub(inCount, planned) {
  return `That was practice, on one holiday and one Mac. The real test runs four times a day until 15 January 2027, and ${inCount} of ${planned} sessions ${inCount === 1 ? 'is' : 'are'} in.`;
}

/** Parts of one trade (same side, kind and price, less than a second apart) as one row. */
export function mergeParts(rows) {
  const out = [];
  for (const r of rows) {
    const last = out.at(-1);
    if (last && last.side === r.side && last.kind === r.kind && last.price === r.price && Math.abs(r.t_us - last.t_us) < 1e6) {
      last.parts += 1;
      last.total += Number(r.qty);
      last.digits = Math.max(last.digits, decimalsOf(r.qty));
    } else {
      out.push({ ...r, parts: 1, total: Number(r.qty), digits: decimalsOf(r.qty) });
    }
  }
  return out;
}
