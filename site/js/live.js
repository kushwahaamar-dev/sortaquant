// The visitor's own connection to the exchange's public price streams. Nothing is sent except the subscription in the address.

export const US_STREAM = 'wss://stream.binance.us:9443/stream?streams=';
export const COM_STREAM = 'wss://data-stream.binance.vision/stream?streams=';

const SILENCE_MS = 15000;
const GIVE_UP_AFTER = 3;

export const nowUs = () => Math.round((performance.timeOrigin + performance.now()) * 1000);

/** One socket that reconnects by itself and reports what it is doing. */
class Link {
  constructor(url, venue, { onLine, onGap, onState }) {
    Object.assign(this, { url, venue, onLine, onGap, onState });
    this.socket = null;
    this.attempts = 0;
    this.everOpened = false;
    this.timer = null;
    this.watchdog = null;
    this.stopped = true;
  }

  start() {
    this.stopped = false;
    this.attempts = 0;
    this.open();
  }

  stop(state = 'stopped') {
    this.stopped = true;
    clearTimeout(this.timer);
    clearInterval(this.watchdog);
    this.close();
    this.onState(state);
  }

  close() {
    const socket = this.socket;
    this.socket = null;
    if (!socket) return;
    socket.onopen = socket.onmessage = socket.onclose = socket.onerror = null;
    try {
      socket.close();
    } catch {
      /* already closed */
    }
    this.onGap(this.venue, 'closed');
  }

  open() {
    this.onState(this.attempts ? 'retrying' : 'connecting');
    let socket;
    try {
      socket = new WebSocket(this.url);
    } catch {
      this.failed();
      return;
    }
    this.socket = socket;
    let last = Date.now();
    socket.onopen = () => {
      this.everOpened = true;
      this.attempts = 0;
      this.onGap(this.venue, 'connected');
      this.onState('live');
    };
    socket.onmessage = (event) => {
      last = Date.now();
      this.onLine(this.venue, event.data, nowUs());
    };
    socket.onerror = () => {};
    socket.onclose = () => {
      this.socket = null;
      clearInterval(this.watchdog);
      this.onGap(this.venue, 'closed');
      this.failed();
    };
    clearInterval(this.watchdog);
    this.watchdog = setInterval(() => {
      if (this.socket && Date.now() - last > SILENCE_MS) {
        this.close();
        this.failed();
      }
    }, 3000);
  }

  failed() {
    if (this.stopped) return;
    this.attempts += 1;
    if (!this.everOpened && this.attempts >= GIVE_UP_AFTER) {
      this.stopped = true;
      clearInterval(this.watchdog);
      this.onState('blocked');
      return;
    }
    this.onState('retrying');
    this.timer = setTimeout(() => this.open(), Math.min(15000, 1000 * 2 ** (this.attempts - 1)));
  }
}

/**
 * The price feed of one pair on Binance.US, and optionally its leader on Binance.com.
 * `onState(venue, state)` states: connecting, live, retrying, blocked (never opened), stopped, paused (tab hidden).
 */
export class Feed {
  constructor({ pair, leader, onLine, onGap, onState }) {
    const lower = pair.toLowerCase();
    this.us = new Link(`${US_STREAM}${lower}@depth20@100ms/${lower}@bookTicker/${lower}@trade`, 'us', { onLine, onGap, onState: (s) => onState('us', s) });
    this.com = leader ? new Link(`${COM_STREAM}${leader.toLowerCase()}@bookTicker`, 'com', { onLine, onGap, onState: (s) => onState('com', s) }) : null;
    this.hidden = false;
    this.onVisibility = () => {
      if (document.hidden) this.pause();
      else this.resume();
    };
    document.addEventListener('visibilitychange', this.onVisibility);
    this.onState = onState;
  }

  start() {
    if (document.hidden) this.pause();
    else this.resume();
  }

  pause() {
    this.hidden = true;
    this.us.stop('paused');
    this.com?.stop('paused');
  }

  resume() {
    this.hidden = false;
    this.us.start();
    this.com?.start();
  }

  stop() {
    document.removeEventListener('visibilitychange', this.onVisibility);
    this.us.stop();
    this.com?.stop();
  }

  retry() {
    this.us.everOpened = false;
    this.resume();
  }
}
