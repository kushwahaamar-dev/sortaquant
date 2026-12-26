// The record: session files from the `results` branch (or the bundled exploratory record and example), reduced
// to what the page shows.
import { median, meanInterval } from './stats.js';

export const RESULTS_BASE = 'https://raw.githubusercontent.com/kushwahaamar-dev/sortaquant/results/';
/** The fan's grey record holds the fills of this many of the latest sessions. The exploratory file holds a sample of about
 * 120 fills per pair spread over every stretch, so it is all kept. */
const KEEP_RECENT_SESSIONS = 4;

/** The study tests a pair only if it was filled on at least this many days (the same number as sortaquant.rule). */
export const MIN_PAIR_DAYS = 8;

export const dayOf = (us) => new Date(us / 1000).toISOString().slice(0, 10);

/** A fill row as the fan draws it. `leader` picks the leading price instead of the pair's own. */
export function fanFill(row, leader = false) {
  const mo = leader ? row.markout_leader_bp : row.markout_own_bp;
  return { side: row.side, mo: [...mo], t_us: row.t_us };
}

/** One session file reduced to per-pair sums, plus the maker fills themselves for the pairs it holds. */
export function summarizeSession(session) {
  const pairs = {};
  for (const p of session.pairs) {
    pairs[p.symbol] = { fills: p.maker_fills, unwinds: p.unwind_fills, net: Number(p.net_quote), holes: p.trade_id_holes, mo1Sum: 0, mo1N: 0 };
  }
  const fills = {};
  for (const row of session.fills) {
    if (row.kind !== 'maker') continue;
    (fills[row.pair] ??= []).push(row);
    const v = row.markout_own_bp[1];
    if (v !== null) {
      pairs[row.pair].mo1Sum += v;
      pairs[row.pair].mo1N += 1;
    }
  }
  const gaps = session.feed.reduce((n, f) => n + f.gaps.length, 0);
  return {
    day: dayOf(session.start_us),
    start_us: session.start_us,
    end_us: session.end_us,
    pairs,
    fills,
    gaps,
    longestSilenceS: Math.max(...session.feed.map((f) => f.longest_silence_us)) / 1e6,
  };
}

/** Fills less than this far apart (parts of one sweep through the book) count as one. */
const SAME_BURST_US = 1e6;

/** Time between one burst of fills and the next in one session, in seconds. */
export function waits(rows) {
  const starts = [];
  let last = -Infinity;
  for (const row of rows) {
    if (row.t_us - last >= SAME_BURST_US) starts.push(row.t_us);
    last = row.t_us;
  }
  return starts.slice(1).map((t, i) => (t - starts[i]) / 1e6);
}

/** What the table and the fan need, from a list of session summaries (oldest first). */
export function buildRecord(summaries, kind) {
  const days = [...new Set(summaries.map((s) => s.day))].sort();
  const symbols = [...new Set(summaries.flatMap((s) => Object.keys(s.pairs)))];
  const perPair = {};
  const looks = symbols.filter((sym) => days.filter((d) => summaries.some((s) => s.day === d && sym in s.pairs)).length >= 2).length || 1;
  const dayNets = days.map((day) => {
    const inDay = summaries.filter((s) => s.day === day);
    return { day, byPair: Object.fromEntries(symbols.map((sym) => [sym, sum(inDay.map((s) => s.pairs[sym]?.net ?? 0))])), seen: Object.fromEntries(symbols.map((sym) => [sym, inDay.some((s) => sym in s.pairs)])) };
  });
  for (const sym of symbols) {
    const dayRows = days.map((day) => {
      const inDay = summaries.filter((s) => s.day === day && sym in s.pairs);
      return { day, net: sum(inDay.map((s) => s.pairs[sym].net)), fills: sum(inDay.map((s) => s.pairs[sym].fills)), mo1Sum: sum(inDay.map((s) => s.pairs[sym].mo1Sum)), mo1N: sum(inDay.map((s) => s.pairs[sym].mo1N)), seen: inDay.length > 0 };
    }).filter((d) => d.seen);
    const netCents = dayRows.map((d) => d.net * 100);
    const mo1 = dayRows.filter((d) => d.mo1N > 0).map((d) => d.mo1Sum / d.mo1N);
    const allWaits = summaries.flatMap((s) => (s.fills[sym] ? waits(s.fills[sym]) : []));
    perPair[sym] = {
      days: dayRows.length,
      activeDays: dayRows.filter((d) => d.fills > 0).length,
      fills: sum(dayRows.map((d) => d.fills)),
      netCentsPerDay: meanInterval(netCents, 0.95, looks),
      mo1bp: meanInterval(mo1, 0.95, looks),
      medianWaitS: median(allWaits),
    };
  }
  const totalPerDay = dayNets.map((d) => symbols.reduce((a, sym) => a + d.byPair[sym], 0) * 100);
  return {
    kind,
    sessions: summaries.length,
    days,
    symbols,
    looks,
    perPair,
    all: { netCentsPerDay: meanInterval(totalPerDay), fills: sum(Object.values(perPair).map((p) => p.fills)) },
    gapSessions: summaries.filter((s) => s.gaps > 0).length,
    longestSilenceS: Math.max(0, ...summaries.map((s) => s.longestSilenceS)),
    first: summaries.length ? summaries[0].start_us : null,
    last: summaries.length ? summaries[summaries.length - 1].end_us : null,
    recentFills: Object.fromEntries((kind === 'exploratory' ? summaries : summaries.slice(-KEEP_RECENT_SESSIONS)).flatMap((s) => Object.entries(s.fills)).reduce((m, [sym, rows]) => m.set(sym, [...(m.get(sym) ?? []), ...rows]), new Map())),
  };
}

const sum = (xs) => xs.reduce((a, b) => a + b, 0);

async function getJson(url, fetchFn) {
  const response = await fetchFn(url);
  if (response.status === 404) return { missing: true };
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return { json: await response.json() };
}

/**
 * Reads the results branch. `state` is "ok", "missing" (no results branch or no index yet) or "unreachable".
 * `onProgress(done, total)` is called as session files arrive.
 */
export async function loadResults({ fetchFn = fetch, base = RESULTS_BASE, onProgress = () => {}, limit = 4 } = {}) {
  let index;
  try {
    index = await getJson(`${base}index.json`, fetchFn);
  } catch {
    return { state: 'unreachable' };
  }
  if (index.missing || !index.json.sessions?.length) return { state: 'missing' };
  const entries = index.json.sessions;
  const summaries = new Array(entries.length);
  let next = 0;
  let done = 0;
  const worker = async () => {
    while (next < entries.length) {
      const i = next++;
      const file = await getJson(`${base}${entries[i].path}`, fetchFn);
      if (!file.missing) summaries[i] = summarizeSession(file.json);
      onProgress(++done, entries.length);
    }
  };
  try {
    await Promise.all(Array.from({ length: Math.min(limit, entries.length) }, worker));
  } catch {
    return { state: 'unreachable' };
  }
  return { state: 'ok', record: buildRecord(summaries.filter(Boolean), 'results') };
}

/** The exploratory record: the headline robot on each ten-minute stretch of the tape recorded before the study. */
export async function loadExploratory(fetchFn = fetch, url = 'example/exploratory.json') {
  const response = await fetchFn(url);
  if (!response.ok) throw new Error(`exploratory: ${response.status}`);
  const file = await response.json();
  const summaries = file.stretches.map((s) => ({ ...summarizeSession(s), day: new Date(s.start_us / 1000).toISOString().slice(0, 16) }));
  return buildRecord(summaries, 'exploratory');
}

export async function loadExample(fetchFn = fetch, url = 'example/session.json') {
  const response = await fetchFn(url);
  if (!response.ok) throw new Error(`example: ${response.status}`);
  const session = await response.json();
  return { session, record: buildRecord([summarizeSession(session)], 'example') };
}
