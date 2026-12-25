// The engine as the page uses it: the Rust crate compiled to WebAssembly, fed in the recorder's own line format.
import init, { Session } from '../pkg/web.js';

let loading = null;

/** Loads the WebAssembly once. In a browser call it with no argument; node tests pass the file's bytes. */
export function loadEngine(bytes) {
  loading ??= init(bytes ? { module_or_path: bytes } : undefined);
  return loading;
}

export const DEFAULTS = { strategy: 'plain', queue_rule: 'strict', fees: 'making_is_free' };

export function configJson(pair, options = {}) {
  return JSON.stringify({ ...DEFAULTS, ...options, pairs: pair ? [].concat(pair) : [] });
}

/** The recorder's line: receive time in nanoseconds, then the exchange message exactly as it arrived. */
export function messageLine(nowUs, raw) {
  return `{"r":${nowUs}000,"m":${raw}}`;
}

export function gapLine(nowUs, reason) {
  return `{"r":${nowUs}000,"gap":${JSON.stringify(reason)}}`;
}

/** One paper session of one pair. */
export class Robot {
  constructor(pair, options, codeHash = 'web') {
    this.session = new Session(configJson(pair, options), codeHash);
    this.badLines = 0;
  }

  feed(venue, line) {
    try {
      this.session.feed_line(venue, line);
    } catch {
      this.badLines += 1;
    }
  }

  tick(nowUs) {
    this.session.tick(nowUs);
  }

  snapshot() {
    return JSON.parse(this.session.snapshot());
  }

  fillsFrom(index) {
    return JSON.parse(this.session.fills_from(index));
  }

  finish() {
    return JSON.parse(this.session.finish());
  }
}

/** True when the engine can run this setting. Settings the engine has not built yet throw when a session is made. */
export function isBuilt(options) {
  try {
    new Robot('BTCUSD', options).session.free();
    return true;
  } catch {
    return false;
  }
}

/** The clock ticks the engine's own replay adds: one whenever the stream passes a second boundary. */
export function* withTicks(items) {
  let next = null;
  for (const item of items) {
    next ??= (Math.floor(item.us / 1e6) + 1) * 1e6;
    while (next <= item.us) {
      yield { tick: next };
      next += 1e6;
    }
    yield item;
  }
}
