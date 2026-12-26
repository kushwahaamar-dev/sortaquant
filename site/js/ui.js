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

const CALL = { yes: 'Yes', no: 'No', cant_tell: 'Can\u2019t tell', 'too thin': 'Too few days to test', 'no fills': 'No fills' };

function result(p, unit) {
  const e = p.estimate;
  if (!e) return `<td class="num" data-label="Result" data-field="net"><span class="range">${p.result === 'too thin' ? `filled on ${p.active_units} ${p.active_units === 1 ? unit : unit + 's'} only` : 'no fills'}</span></td>`;
  return `<td class="num" data-label="Result, basis points of the money traded" data-field="net"><span class="v">${signed(e.bp, 2)} bp</span><small class="range">${signed(e.lo, 2)} to ${signed(e.hi, 2)}</small></td>`;
}

/** The rows of the table of pairs: every pair of the record, busiest first, with the totals row on top. */
export function recordRows(record, labels, limit = Infinity, unit = 'day') {
  const rows = [];
  const all = record.all;
  const total = all.estimate ? result({ estimate: all.estimate }, unit) : '<td class="num" data-label="Result" data-field="net">\u2013</td>';
  rows.push(`<tr class="all"><th scope="row">All pairs together</th>
    <td class="num" data-label="Fills" data-field="fills">${plain(all.fills, 0)}<small class="range">${plain(all.bursts, 0)} bursts</small></td>
    <td class="num" data-label="Typical time between bursts">\u2013</td>
    <td class="num" data-label="Price 1 s after a fill">\u2013</td>
    ${total}
    <td class="num" data-label="Does it earn money?" data-field="call">${CALL[all.result]}</td></tr>`);
  const sorted = [...record.pairs].sort((a, b) => b.fills - a.fills);
  for (const p of sorted.slice(0, limit)) {
    const price1 = p.mo1_bp === null ? '\u2013' : `${signed(p.mo1_bp, 1)} bp`;
    rows.push(`<tr data-pair="${p.symbol}"><th scope="row">${labels[p.symbol] ?? p.symbol}</th>
      <td class="num" data-label="Fills" data-field="fills">${plain(p.fills, 0)}<small class="range">${plain(p.bursts, 0)} bursts</small></td>
      <td class="num" data-label="Typical time between bursts" data-field="wait">${seconds(p.wait_s)}</td>
      <td class="num" data-label="Price 1 s after a fill" data-field="mo1">${price1}</td>
      ${result(p, unit)}
      <td class="num" data-label="Does it earn money?" data-field="call">${CALL[p.result]}</td></tr>`);
  }
  return rows.join('\n');
}

/**
 * One plain sentence on what the record says, for the top of the page. It repeats the record's own estimate
 * and names the record it comes from.
 */
export function answerText(record) {
  if (!record) return '';
  const all = record.all;
  if (!all.estimate) return 'There is no estimate yet.';
  const { bp, lo, hi } = all.estimate;
  const verdict = hi < 0 ? 'lost money' : lo > 0 ? 'made money' : 'neither clearly made nor lost money';
  const range = `${signed(lo, 2)} to ${signed(hi, 2)}`;
  if (record.kind === 'results') {
    return `The study so far: over ${record.units} ${record.units === 1 ? 'day' : 'days'} the plain robot ${verdict}, ${signed(bp, 2)} basis points of the money it traded (95 % interval ${range}). Interim; the verdict comes on 15 January 2027.`;
  }
  const hours = plain(record.sessions / 6, 1);
  return `Before the study began, on ${hours} hours of a holiday, a plain robot ${verdict}: ${signed(bp, 2)} basis points of the money it traded (95 % interval ${range}). Exploratory, not the study\u2019s verdict.`;
}

/** The study's own sentence, as the results branch has it so far, or a note that there is nothing yet. */
export function verdictHtml(record, summary) {
  if (!record || !summary) return '<p><strong>No verdict yet.</strong> The study has not produced any sessions.</p>';
  const counted = `${summary.sessions_counted} of ${summary.sessions} sessions count, on ${summary.days} days.`;
  return `<p><strong>No verdict yet.</strong> The study prints its verdict on 15 January 2027. This is the same sentence computed on what exists so far, and it will change. ${counted}</p><p class="interim">${summary.verdict_text}</p>`;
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
