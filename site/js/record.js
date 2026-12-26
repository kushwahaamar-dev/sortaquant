// The record: what the page draws comes from two files on the `results` branch, summary.json and record.json
// (written by `refresh`), or from the exploratory record that ships with the page, which has the shape of
// record.json. The page does no statistics on them. Intervals and the words yes, no and can't tell are the
// study's own.

export const RESULTS_BASE = 'https://raw.githubusercontent.com/kushwahaamar-dev/sortaquant/results/';

/** A fill row as the fan draws it. `leader` picks the leading price instead of the pair's own. */
export function fanFill(row, leader = false) {
  const mo = leader ? row.markout_leader_bp : row.markout_own_bp;
  return { side: row.side, mo: [...mo], t_us: row.t_us };
}

const pairRow = (record, symbol) => record?.pairs.find((p) => p.symbol === symbol);
export const waitFor = (record, symbol) => pairRow(record, symbol)?.wait_s ?? null;

async function getJson(url, fetchFn) {
  const response = await fetchFn(url);
  if (response.status === 404) return { missing: true };
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return { json: await response.json() };
}

/**
 * Reads the results branch. `state` is "ok", "missing" (no results branch or no sessions yet) or "unreachable".
 * Two small files are read, however many sessions there are.
 */
export async function loadResults({ fetchFn = fetch, base = RESULTS_BASE } = {}) {
  try {
    const [summary, record] = await Promise.all([getJson(`${base}summary.json`, fetchFn), getJson(`${base}record.json`, fetchFn)]);
    if (summary.missing || record.missing || !record.json.sessions) return { state: 'missing' };
    return { state: 'ok', record: record.json, summary: summary.json };
  } catch {
    return { state: 'unreachable' };
  }
}

/** The exploratory record: the plain robot on each ten-minute stretch of the tape recorded before the study. */
export async function loadExploratory(fetchFn = fetch, url = 'example/exploratory.json') {
  const response = await fetchFn(url);
  if (!response.ok) throw new Error(`exploratory: ${response.status}`);
  return response.json();
}

export async function loadExample(fetchFn = fetch, url = 'example/session.json') {
  const response = await fetchFn(url);
  if (!response.ok) throw new Error(`example: ${response.status}`);
  return response.json();
}
