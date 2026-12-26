// The chart: one thin line per trade, starting at zero and following the price for five minutes, on graph paper.
import { meanInterval, quantile } from './stats.js';

export const HORIZONS_S = [0.1, 1, 5, 30, 300];
export const HORIZON_LABELS = ['0.1 s', '1 s', '5 s', '30 s', '5 min'];

// Time is stretched so that 0.1 s and 5 minutes both have room. Position 0 is the fill itself.
const stretch = (s) => Math.log1p(s / 0.05) / Math.log1p(300 / 0.05);
const X = [0, ...HORIZONS_S.map(stretch)];

// The vertical axis is linear near zero and compresses big moves, so an average of one cent and a swing of twenty both show.
const SOFT = 1;
const TICKS = [0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000];

/** An average is drawn only from this many fills at a moment, and called rough below the second number. */
export const MIN_AVERAGE = 10;
export const ROUGH_BELOW = 30;

const GROW_MS = 650;
const SETTLE_MS = 1800;
const ease = (t) => 1 - (1 - t) ** 3;

function niceCeil(x) {
  const exp = 10 ** Math.floor(Math.log10(x));
  for (const m of [1, 2, 2.5, 5, 10]) if (m * exp >= x) return m * exp;
  return 10 * exp;
}

/** Mean and interval of the markouts at each horizon. */
export function summarize(fills) {
  return HORIZONS_S.map((_, i) => meanInterval(fills.map((f) => f.mo[i]).filter((v) => v !== null && v !== undefined)));
}

export class Fan {
  constructor(canvas, { reducedMotion = false, onHover = () => {} } = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.reducedMotion = reducedMotion;
    this.onHover = onHover;
    this.live = [];
    this.liveName = 'your robot';
    this.recordName = 'the practice record';
    this.record = [];
    this.backdrop = [];
    this.note = '';
    this.showRecord = true;
    this.yMax = 4;
    this.yTarget = 4;
    this.hover = null;
    this.frame = 0;
    this.dirty = true;
    const poke = () => this.draw();
    new ResizeObserver(poke).observe(canvas);
    canvas.addEventListener('pointermove', (e) => this.point(e));
    canvas.addEventListener('pointerleave', () => this.setHover(null));
    canvas.addEventListener('keydown', (e) => this.key(e));
    canvas.addEventListener('blur', () => this.setHover(null));
  }

  setLive(fills) {
    this.live = fills;
    this.draw();
  }

  setRecord(fills) {
    this.record = fills;
    this.draw();
  }

  /** Pale lines from another source, drawn only until the first live trade. They take no part in any average. */
  setBackdrop(fills, note) {
    this.backdrop = fills;
    this.note = note;
    this.draw();
  }

  setShowRecord(on) {
    this.showRecord = on;
    this.draw();
  }

  summary() {
    return { live: summarize(this.live), record: summarize(this.record) };
  }

  setHover(index) {
    if (index === this.hover) return;
    this.hover = index;
    this.onHover(index);
    this.draw();
  }

  point(event) {
    const { left, width } = this.canvas.getBoundingClientRect();
    const x = event.clientX - left;
    const { plot } = this.layout(width);
    let best = 0;
    for (let i = 0; i < HORIZONS_S.length; i++) {
      if (Math.abs(plot.x + X[i + 1] * plot.w - x) < Math.abs(plot.x + X[best + 1] * plot.w - x)) best = i;
    }
    this.setHover(best);
  }

  key(event) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (event.key === 'Escape') this.setHover(null);
    if (!step) return;
    event.preventDefault();
    const next = this.hover === null ? (step > 0 ? 0 : HORIZONS_S.length - 1) : this.hover + step;
    this.setHover(Math.min(HORIZONS_S.length - 1, Math.max(0, next)));
  }

  layout(width, extra = 0) {
    const compact = width < 560;
    const height = this.canvas.getBoundingClientRect().height;
    const margin = { l: compact ? 36 : 60, r: compact ? 28 : 200, t: 40 + extra, b: 32 };
    return { compact, plot: { x: margin.l, y: margin.t, w: width - margin.l - margin.r, h: height - margin.t - margin.b } };
  }

  colors() {
    const css = getComputedStyle(this.canvas);
    const get = (name) => css.getPropertyValue(name).trim();
    return { buy: get('--buy'), sell: get('--sell'), ink: get('--ink'), muted: get('--quiet'), fine: get('--fine'), strong: get('--strong'), past: get('--past'), paper: get('--paper') };
  }

  targetScale(lines) {
    const values = [];
    const stride = Math.max(1, Math.floor(lines.length / 1500));
    for (let i = 0; i < lines.length; i += stride) for (const v of lines[i].mo) if (v !== null && v !== undefined) values.push(Math.abs(v));
    if (values.length < 3) return 4;
    return niceCeil(Math.max(1, quantile(values, 0.98) * 1.1));
  }

  draw() {
    if (this.frame) return;
    this.frame = requestAnimationFrame((now) => {
      this.frame = 0;
      this.paint(now);
    });
  }

  paint(now) {
    const canvas = this.canvas;
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const dpr = window.devicePixelRatio || 1;
    const pixelW = Math.round(rect.width * dpr);
    const pixelH = Math.round(rect.height * dpr);
    if (canvas.width !== pixelW || canvas.height !== pixelH) {
      canvas.width = pixelW;
      canvas.height = pixelH;
    }
    const ctx = this.ctx;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, rect.width, rect.height);
    const c = this.colors();
    const waiting = this.showRecord && this.live.length === 0;
    const noteLines = waiting && this.note ? this.wrap(ctx, this.note, rect.width - 20) : [];
    const { plot, compact } = this.layout(rect.width, noteLines.length ? noteLines.length * 16 + 4 : 0);
    const shown = this.showRecord ? [...this.record, ...this.live] : this.live;

    this.yTarget = this.targetScale(shown);
    if (this.reducedMotion || Math.abs(this.yMax - this.yTarget) < this.yTarget * 0.002) this.yMax = this.yTarget;
    else this.yMax += (this.yTarget - this.yMax) * 0.18;
    const span = Math.log1p(this.yMax / SOFT);
    const y = (v) => plot.y + plot.h / 2 - (Math.sign(v) * Math.log1p(Math.abs(v) / SOFT) / span) * (plot.h / 2);
    const px = (i) => plot.x + X[i] * plot.w;

    this.grid(ctx, c, plot, y, rect.width, rect.height);

    ctx.save();
    ctx.beginPath();
    ctx.rect(plot.x - 1, plot.y - 1, plot.w + 2, plot.h + 2);
    ctx.clip();
    let animating = Math.abs(this.yMax - this.yTarget) > 1e-9;
    if (waiting && this.backdrop.length) this.batch(ctx, this.backdrop, c.past, px, y, 1, this.alphaFor(this.backdrop.length, 0.6));
    if (this.showRecord) this.batch(ctx, this.record, c.past, px, y, 1, this.alphaFor(this.record.length, 0.6));
    const settled = [];
    const fresh = [];
    for (const fill of this.live) (!this.reducedMotion && now - fill.born < SETTLE_MS ? fresh : settled).push(fill);
    for (const side of ['buy', 'sell']) {
      const group = settled.filter((f) => f.side === side);
      const total = this.live.filter((f) => f.side === side).length;
      this.batch(ctx, group, c[side], px, y, 1.1, this.alphaFor(total, 0.62));
    }
    for (const fill of fresh) {
      const age = now - fill.born;
      this.one(ctx, fill, c[fill.side], px, y, ease(Math.min(1, age / GROW_MS)), 0.95 - 0.95 * Math.min(1, age / SETTLE_MS) + this.alphaFor(this.live.length, 0.62), 1.6);
      animating = true;
    }
    ctx.restore();

    const sums = this.summary();
    if (this.showRecord) this.average(ctx, sums.record, c.muted, c.muted, px, y, plot, { dash: [5, 4], bandAlpha: 0.1, width: 2 });
    if (this.live.length >= MIN_AVERAGE) this.average(ctx, sums.live, c.ink, c.ink, px, y, plot, { dash: [], bandAlpha: 0.14, width: 3.2, halo: c.paper });
    this.labels(ctx, c, sums, px, y, plot, compact);
    this.noteText(ctx, c, noteLines);
    this.hoverRule(ctx, c, sums, px, y, plot);
    if (animating) this.draw();
  }

  alphaFor(n, top) {
    return Math.min(top, Math.max(0.07, 3 / Math.sqrt(n + 1)));
  }

  path(ctx, fill, px, y, progress = 1) {
    const pts = [[px(0), y(0)]];
    for (let i = 0; i < HORIZONS_S.length; i++) {
      const v = fill.mo[i];
      if (v === null || v === undefined) break;
      pts.push([px(i + 1), y(v)]);
    }
    if (pts.length < 2) return;
    const limit = px(0) + (pts[pts.length - 1][0] - px(0)) * progress;
    ctx.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) {
      const [x1, y1] = pts[i];
      if (x1 <= limit) ctx.lineTo(x1, y1);
      else {
        const [x0, y0] = pts[i - 1];
        const t = (limit - x0) / (x1 - x0);
        ctx.lineTo(limit, y0 + (y1 - y0) * t);
        break;
      }
    }
  }

  batch(ctx, fills, color, px, y, width, alpha) {
    if (!fills.length) return;
    ctx.beginPath();
    for (const fill of fills) this.path(ctx, fill, px, y);
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.lineJoin = 'round';
    ctx.stroke();
    ctx.globalAlpha = 1;
  }

  one(ctx, fill, color, px, y, progress, alpha, width) {
    ctx.beginPath();
    this.path(ctx, fill, px, y, progress);
    ctx.globalAlpha = Math.min(1, alpha);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke();
    ctx.globalAlpha = 1;
  }

  average(ctx, summary, line, band, px, y, plot, { dash, bandAlpha, width, halo = null }) {
    const pts = [[0, 0, 0, 0]];
    let fewest = Infinity;
    for (let i = 0; i < summary.length; i++) {
      const s = summary[i];
      if (s.mean === null || s.n < MIN_AVERAGE) break;
      fewest = Math.min(fewest, s.n);
      pts.push([i + 1, s.mean, s.lo ?? s.mean, s.hi ?? s.mean]);
    }
    if (pts.length < 2) return;
    const rough = fewest < ROUGH_BELOW;
    ctx.save();
    ctx.beginPath();
    ctx.rect(plot.x - 1, plot.y - 1, plot.w + 2, plot.h + 2);
    ctx.clip();
    ctx.beginPath();
    pts.forEach(([i, , , hi], k) => (k ? ctx.lineTo(px(i), y(hi)) : ctx.moveTo(px(i), y(hi))));
    [...pts].reverse().forEach(([i, , lo]) => ctx.lineTo(px(i), y(lo)));
    ctx.closePath();
    ctx.globalAlpha = rough ? bandAlpha / 2 : bandAlpha;
    ctx.fillStyle = band;
    ctx.fill();
    ctx.globalAlpha = 1;
    ctx.beginPath();
    pts.forEach(([i, m], k) => (k ? ctx.lineTo(px(i), y(m)) : ctx.moveTo(px(i), y(m))));
    ctx.lineJoin = 'round';
    if (halo) {
      ctx.strokeStyle = halo;
      ctx.lineWidth = width + 3;
      ctx.stroke();
    }
    ctx.setLineDash(rough ? [2, 4] : dash);
    ctx.strokeStyle = line;
    ctx.lineWidth = width;
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = line;
    for (const [i, m] of pts.slice(1)) {
      ctx.beginPath();
      ctx.arc(px(i), y(m), 3, 0, 2 * Math.PI);
      ctx.fill();
    }
    ctx.restore();
  }

  grid(ctx, c, plot, y, width, height) {
    ctx.fillStyle = c.paper;
    ctx.fillRect(0, 0, width, height);
    // The fine paper runs edge to edge, in squares of 12 pixels from the zero line.
    const step = 12;
    const zero = Math.round(y(0)) + 0.5;
    ctx.beginPath();
    for (let yy = zero % step; yy <= height; yy += step) {
      ctx.moveTo(0, yy);
      ctx.lineTo(width, yy);
    }
    for (let xx = (plot.x % step) + 0.5; xx <= width; xx += step) {
      ctx.moveTo(xx, 0);
      ctx.lineTo(xx, height);
    }
    ctx.strokeStyle = c.fine;
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.font = '600 12px "Libre Franklin", system-ui, sans-serif';
    ctx.textBaseline = 'middle';
    const marks = TICKS.filter((t) => t <= this.yMax * 1.001 && (t >= 1 || this.yMax <= 4));
    const placed = [];
    for (const v of [0, ...marks, ...marks.map((t) => -t)]) {
      const yy = Math.round(y(v)) + 0.5;
      const isZero = v === 0;
      ctx.beginPath();
      ctx.moveTo(0, yy);
      ctx.lineTo(width, yy);
      ctx.strokeStyle = isZero ? c.ink : c.strong;
      ctx.lineWidth = isZero ? 1.6 : 1;
      ctx.stroke();
      ctx.fillStyle = c.muted;
      ctx.textAlign = 'right';
      const crowded = placed.some((other) => Math.abs(other - yy) < 13);
      if (!crowded) placed.push(yy);
      if (!crowded) ctx.fillText(`${v > 0 ? '+' : v < 0 ? '\u2212' : ''}${Math.abs(v)}`, plot.x - 8, yy - 8);
    }
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    ctx.fillStyle = c.muted;
    ctx.font = '500 12px "Libre Franklin", system-ui, sans-serif';
    ctx.beginPath();
    ctx.moveTo(plot.x + 0.5, 0);
    ctx.lineTo(plot.x + 0.5, height);
    ctx.strokeStyle = c.strong;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillText('trade', plot.x, plot.y + plot.h + 9);
    HORIZON_LABELS.forEach((label, i) => {
      const x = Math.round(plot.x + X[i + 1] * plot.w) + 0.5;
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, plot.y + plot.h + 5);
      ctx.strokeStyle = c.strong;
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillText(label, x, plot.y + plot.h + 9);
    });
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillStyle = c.ink;
    ctx.font = '650 12px "Libre Franklin", system-ui, sans-serif';
    ctx.fillText('cents per 100 dollars', 8, 8);
    ctx.fillStyle = c.muted;
    ctx.font = '500 12px "Libre Franklin", system-ui, sans-serif';
    ctx.fillText('in the robot\u2019s favour', plot.x + 8, plot.y + 6);
    ctx.textBaseline = 'bottom';
    ctx.fillText('against the robot', plot.x + 8, plot.y + plot.h - 6);
  }

  labels(ctx, c, sums, px, y, plot, compact) {
    const entries = [];
    const last = (summary) => {
      for (let i = summary.length - 1; i >= 0; i--) if (summary[i].mean !== null) return [i + 1, summary[i].mean];
      return null;
    };
    const lastEnough = (summary) => last(summary.map((s) => (s.n >= MIN_AVERAGE ? s : { mean: null })));
    if (this.live.length >= MIN_AVERAGE) entries.push({ at: lastEnough(sums.live), text: `${this.liveName}, average`, color: c.ink });
    if (this.showRecord && this.record.length) entries.push({ at: lastEnough(sums.record), text: `${this.recordName}, average`, color: c.muted });
    ctx.font = '700 12.5px "Libre Franklin", system-ui, sans-serif';
    ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round';
    ctx.lineWidth = 4;
    ctx.textAlign = compact ? 'right' : 'left';
    let previous = -Infinity;
    for (const e of entries.filter((e) => e.at).sort((a, b) => y(a.at[1]) - y(b.at[1]))) {
      const yy = Math.max(y(e.at[1]) + (compact ? -12 : 0), previous + 19);
      const xx = compact ? plot.x + plot.w - 2 : px(e.at[0]) + 10;
      ctx.strokeStyle = c.paper;
      ctx.strokeText(e.text, xx, yy);
      ctx.fillStyle = e.color;
      ctx.fillText(e.text, xx, yy);
      previous = yy;
    }
  }

  wrap(ctx, text, room) {
    ctx.font = '600 13px "Libre Franklin", system-ui, sans-serif';
    const lines = [];
    let line = '';
    for (const word of text.split(' ')) {
      const next = line ? `${line} ${word}` : word;
      if (line && ctx.measureText(next).width > room) {
        lines.push(line);
        line = word;
      } else line = next;
    }
    lines.push(line);
    return lines;
  }

  /** The note about the pale lines sits in its own band above the scale, so nothing in the plot can touch it. */
  noteText(ctx, c, lines) {
    ctx.font = '600 13px "Libre Franklin", system-ui, sans-serif';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillStyle = c.ink;
    lines.forEach((text, i) => ctx.fillText(text, 10, 28 + i * 16));
  }

  hoverRule(ctx, c, sums, px, y, plot) {
    if (this.hover === null) return;
    const i = this.hover + 1;
    const x = px(i);
    ctx.beginPath();
    ctx.moveTo(x, plot.y);
    ctx.lineTo(x, plot.y + plot.h);
    ctx.strokeStyle = c.ink;
    ctx.lineWidth = 1;
    ctx.stroke();
    for (const [summary, color, on] of [[sums.record, c.muted, this.showRecord], [sums.live, c.ink, this.live.length >= MIN_AVERAGE]]) {
      const s = summary[this.hover];
      if (!on || s.mean === null || s.n < MIN_AVERAGE) continue;
      ctx.beginPath();
      ctx.arc(x, y(s.mean), 4, 0, 2 * Math.PI);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.strokeStyle = c.paper;
      ctx.lineWidth = 2;
      ctx.stroke();
    }
  }
}
