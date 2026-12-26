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

/** What one row of the record's table counts: days in the study, ten-minute stretches in the exploratory record. */
export const resultName = (record) => (record.kind === 'results' ? 'Result per day' : 'Result per 10 minutes');
export const unitName = (record) => (record.kind === 'results' ? 'Days' : 'Stretches');

/** The rows of the table of pairs: every pair of the record, busiest first, with the totals row on top. */
export function recordRows(record, labels) {
  const rows = [];
  const all = record.all;
  rows.push(`<tr class="all"><th scope="row">All pairs together</th>
    <td class="num" data-label="Fills" data-field="fills">${plain(all.fills, 0)}</td>
    <td class="num" data-label="Typical time between fills">\u2013</td>
    <td class="num" data-label="Price 1 s after a fill">\u2013</td>
    ${interval(all.netCentsPerDay, 1, '\u00A2').replace('<td class="num">', '<td class="num" data-label="${resultName(record)}" data-field="net">')}
    <td class="num" data-label="${unitName(record)}" data-field="days">${record.days.length}</td></tr>`);
  const symbols = [...record.symbols].sort((a, b) => record.perPair[b].fills - record.perPair[a].fills);
  for (const sym of symbols) {
    const p = record.perPair[sym];
    rows.push(`<tr data-pair="${sym}"><th scope="row">${labels[sym] ?? sym}</th>
      <td class="num" data-label="Fills" data-field="fills">${plain(p.fills, 0)}</td>
      <td class="num" data-label="Typical time between fills" data-field="wait">${seconds(p.medianWaitS)}</td>
      ${interval(p.mo1bp, 1, 'bp').replace('<td class="num">', '<td class="num" data-label="Price 1 s after a fill" data-field="mo1">')}
      ${interval(p.netCentsPerDay, 1, '\u00A2').replace('<td class="num">', '<td class="num" data-label="${resultName(record)}" data-field="net">')}
      <td class="num" data-label="${unitName(record)}" data-field="days">${p.days}</td></tr>`);
  }
  return rows.join('\n');
}
