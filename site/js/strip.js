// The strip of scheduled sessions. The study runs at 03:07, 09:07, 15:07 and 21:07 UTC from 26 December 2026
// 15:07 to 15 January 2027, which is 80 sessions. What the page knows about each one comes from the two result
// files, which count sessions and say how many were dropped and why, but do not list them one by one. So a mark
// says whether its time has passed and whether the record reaches it, and the counts say the rest.

const MIN = 60_000_000;
const HOUR = 60 * MIN;
const HOURS = [3, 9, 15, 21];
export const SESSION_US = 50 * MIN;
export const FIRST_US = Date.UTC(2026, 11, 26, 15, 7) * 1000;
export const LAST_US = Date.UTC(2027, 0, 15, 9, 7) * 1000;
export const PLANNED = 80;
const REPO = 'https://github.com/kushwahaamar-dev/sortaquant/tree/results/sessions/';

/** Every scheduled start in microseconds. A recorded session just before the first slot (09:07 on 26 December) is added. */
export function schedule(firstRecordedUs = null) {
  const out = [];
  for (let day = Date.UTC(2026, 11, 26); day <= Date.UTC(2027, 0, 15); day += 24 * 3600_000) {
    for (const h of HOURS) {
      const us = (day + (h * 60 + 7) * 60_000) * 1000;
      if (us >= FIRST_US && us <= LAST_US) out.push(us);
    }
  }
  if (firstRecordedUs !== null && firstRecordedUs < FIRST_US) {
    const early = [...Array(4).keys()].map((k) => FIRST_US - (k + 1) * 6 * HOUR).find((s) => Math.abs(s - firstRecordedUs) < HOUR);
    if (early) out.unshift(early);
  }
  return out;
}

/** `in`: the record reaches this time. `waiting`: the time has passed but the record has not caught up. `ahead`: not yet. */
export function states(slots, { nowUs, lastUs }) {
  return slots.map((start) => {
    if (lastUs !== null && start <= lastUs) return 'in';
    return start <= nowUs ? 'waiting' : 'ahead';
  });
}

const utc = (us, options) => new Date(us / 1000).toLocaleString('en-GB', { timeZone: 'UTC', ...options });
export const clock = (us) => utc(us, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
export const dayName = (us) => utc(us, { weekday: 'short', day: 'numeric', month: 'long' });

export function dayFolder(us) {
  const d = new Date(us / 1000);
  const two = (n) => String(n).padStart(2, '0');
  return `${REPO}${d.getUTCFullYear()}/${two(d.getUTCMonth() + 1)}/${two(d.getUTCDate())}`;
}

/** What one mark says when it is hovered, focused or tapped. `html` is safe: it holds only numbers and our own words. */
export function markText(start, state) {
  const when = `${dayName(start)}, ${clock(start)} UTC`;
  if (state === 'ahead') return `${when}: not yet run.`;
  const link = `<a href="${dayFolder(start)}">The run files of that day on GitHub</a>`;
  if (state === 'waiting') return `${when}: the time has passed and the result is not in the record yet. ${link} once it is.`;
  return `${when}: inside the record. ${link}.`;
}

/** The plain line under the strip: how many are in, which were dropped and why, and how many are missing. */
export function stripNote({ summary, planned, due }) {
  if (!summary) return '';
  const dropped = Object.entries(summary.sessions_dropped ?? {});
  const droppedCount = dropped.reduce((a, [, n]) => a + n, 0);
  const failed = summary.failures?.length ?? 0;
  const counted = summary.sessions_counted;
  const parts = [`${counted} of ${planned} sessions ${counted === 1 ? 'is in and counts' : 'are in and count'}.`];
  if (droppedCount) parts.push(`${droppedCount} ${droppedCount === 1 ? 'was' : 'were'} dropped by the study\u2019s own rules: ${dropped.map(([why, n]) => `${n} for ${why}`).join(', ')}.`);
  if (failed) parts.push(`${failed} ${failed === 1 ? 'session failed' : 'sessions failed'} with a note on GitHub.`);
  const missed = due - summary.sessions - failed;
  if (missed > 0) parts.push(`${missed} ${missed === 1 ? 'session that was due has' : 'sessions that were due have'} no file yet, either missed or still on their way.`);
  return parts.join(' ');
}

/** The strip as markup: one column per day, one row per start time. */
export function stripHtml(slots, marks, { picked = -1, roving = 0 } = {}) {
  const days = [];
  slots.forEach((start, index) => {
    const day = Math.floor(start / 1000 / 86_400_000);
    if (!days.length || days.at(-1).day !== day) days.push({ day, first: start, items: [] });
    days.at(-1).items.push({ start, index, state: marks[index] });
  });
  const rows = `<li class="day rowlabels" aria-hidden="true"><div class="day-name">UTC<b>&nbsp;</b></div>${HOURS.map((h) => `<span class="slot none">${String(h).padStart(2, '0')}:07</span>`).join('')}</li>`;
  return rows + days
    .map(({ first, items }) => {
      const date = new Date(first / 1000);
      const cells = HOURS.map((h) => {
        const item = items.find((i) => new Date(i.start / 1000).getUTCHours() === h);
        if (!item) return '<span class="slot none" aria-hidden="true"><i></i></span>';
        const label = `${dayName(item.start)}, ${clock(item.start)} UTC, ${{ in: 'in the record', waiting: 'waiting for the record', ahead: 'not yet run' }[item.state]}`;
        return `<button type="button" class="slot ${item.state}${picked === item.index ? ' picked' : ''}" data-index="${item.index}" tabindex="${item.index === roving ? 0 : -1}" aria-label="${label}"><i></i></button>`;
      }).join('');
      const month = date.getUTCDate() === 1 || first === slots[0] ? ' first-of-month' : '';
      const mon = date.toLocaleString('en-GB', { month: 'short', timeZone: 'UTC' });
      return `<li class="day${month}"><div class="day-name">${date.toLocaleString('en-GB', { weekday: 'short', timeZone: 'UTC' })}<b data-month="${mon}">${date.getUTCDate()}</b></div>${cells}</li>`;
    })
    .join('');
}
