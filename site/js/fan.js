// The fan: one thin line per fill, starting at zero and following the price for five minutes.
import { meanInterval, quantile } from './stats.js';

export const HORIZONS_S = [0.1, 1, 5, 30, 300];
export const HORIZON_LABELS = ['0.1 s', '1 s', '5 s', '30 s', '5 min'];

// Time is stretched so that 0.1 s and 5 minutes both have room. Position 0 is the fill itself.
const stretch = (s) => Math.log1p(s / 0.05) / Math.log1p(300 / 0.05);
const X = [0, ...HORIZONS_S.map(stretch)];

// The vertical axis is linear near zero and compresses big moves, so a one basis point average and a twenty basis point swing both show.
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
    this.liveName = 'your fills';
    this.record = [];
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

  layout(width) {
    const compact = width < 560;
    const height = this.canvas.getBoundingClientRect().height;
    const margin = { l: compact ? 34 : 52, r: compact ? 24 : 150, t: compact ? 24 : 18, b: 34 };
    return { compact, plot: { x: margin.l, y: margin.t, w: width - margin.l - margin.r, h: height - margin.t - margin.b } };
  }

  colors() {
    const css = getComputedStyle(this.canvas);
    const get = (name) => css.getPropertyValue(name).trim();
    return { buy: get('--buy'), sell: get('--sell'), ink: get('--ink'), muted: get('--muted'), grid: get('--grid'), past: get('--past'), paper: get('--paper'), accent: get('--accent') };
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
    const { plot, compact } = this.layout(rect.width);
    const shown = this.showRecord ? [...this.record, ...this.live] : this.live;

    this.yTarget = this.targetScale(shown);
    if (this.reducedMotion || Math.abs(this.yMax - this.yTarget) < this.yTarget * 0.002) this.yMax = this.yTarget;
    else this.yMax += (this.yTarget - this.yMax) * 0.18;
    const span = Math.log1p(this.yMax / SOFT);
    const y = (v) => plot.y + plot.h / 2 - (Math.sign(v) * Math.log1p(Math.abs(v) / SOFT) / span) * (plot.h / 2);
    const px = (i) => plot.x + X[i] * plot.w;

    this.grid(ctx, c, plot, y, rect.width);

    ctx.save();
    ctx.beginPath();
    ctx.rect(plot.x - 1, plot.y - 1, plot.w + 2, plot.h + 2);
    ctx.clip();
    let animating = Math.abs(this.yMax - this.yTarget) > 1e-9;
    if (this.showRecord) this.batch(ctx, this.record, c.past, px, y, 1, this.alphaFor(this.record.length, 0.5));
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
    if (this.live.length >= MIN_AVERAGE) this.average(ctx, sums.live, c.accent, c.accent, px, y, plot, { dash: [], bandAlpha: 0.16, width: 3.4, halo: c.paper });
    this.labels(ctx, c, sums, px, y, plot, compact);
    this.hoverRule(ctx, c, sums, px, y, plot);
    if (animating) this.draw();
  }

  alphaFor(n, top) {
    return Math.min(top, Math.max(0.035, 2.4 / Math.sqrt(n + 1)));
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

  grid(ctx, c, plot, y, width) {
    ctx.font = '12px system-ui, sans-serif';
    ctx.textBaseline = 'middle';
    const marks = TICKS.filter((t) => t <= this.yMax * 1.001 && (t >= 1 || this.yMax <= 4));
    for (const v of [0, ...marks, ...marks.map((t) => -t)]) {
      const yy = y(v);
      const zero = v === 0;
      ctx.beginPath();
      ctx.moveTo(plot.x, yy);
      ctx.lineTo(plot.x + plot.w, yy);
      ctx.strokeStyle = zero ? c.muted : c.grid;
      ctx.lineWidth = zero ? 1.4 : 1;
      ctx.stroke();
      ctx.fillStyle = c.muted;
      ctx.textAlign = 'right';
      ctx.fillText(`${v > 0 ? '+' : v < 0 ? '\u2212' : ''}${Math.abs(v)}`, plot.x - 8, yy);
    }
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    ctx.fillStyle = c.muted;
    ctx.fillText('fill', plot.x, plot.y + plot.h + 8);
    HORIZON_LABELS.forEach((label, i) => {
      const x = plot.x + X[i + 1] * plot.w;
      ctx.beginPath();
      ctx.moveTo(x, plot.y);
      ctx.lineTo(x, plot.y + plot.h);
      ctx.strokeStyle = c.grid;
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillText(label, x, plot.y + plot.h + 8);
    });
    if (width >= 560) {
      ctx.save();
      ctx.translate(12, plot.y + plot.h / 2);
      ctx.rotate(-Math.PI / 2);
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('price moved, basis points', 0, 0);
      ctx.restore();
    }
    if (width < 560) {
      ctx.textAlign = 'left';
      ctx.textBaseline = 'top';
      ctx.fillText('price moved, basis points', 4, 2);
    }
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillText('in the robot\u2019s favour', plot.x + 8, plot.y + 4);
    ctx.textBaseline = 'bottom';
    ctx.fillText('against the robot', plot.x + 8, plot.y + plot.h - 4);
  }

  labels(ctx, c, sums, px, y, plot, compact) {
    if (compact) return;
    const entries = [];
    const last = (summary) => {
      for (let i = summary.length - 1; i >= 0; i--) if (summary[i].mean !== null) return [i + 1, summary[i].mean];
      return null;
    };
    const lastEnough = (summary) => last(summary.map((s) => (s.n >= MIN_AVERAGE ? s : { mean: null })));
    if (this.live.length >= MIN_AVERAGE) entries.push({ at: lastEnough(sums.live), text: `average of ${this.liveName}`, color: c.accent });
    if (this.showRecord && this.record.length) entries.push({ at: lastEnough(sums.record), text: 'average of the record', color: c.muted });
    ctx.font = '600 12px system-ui, sans-serif';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    let previous = -Infinity;
    for (const e of entries.filter((e) => e.at).sort((a, b) => y(a.at[1]) - y(b.at[1]))) {
      const yy = Math.max(y(e.at[1]), previous + 16);
      ctx.lineJoin = 'round';
      ctx.lineWidth = 4;
      ctx.strokeStyle = c.paper;
      ctx.strokeText(e.text, px(e.at[0]) + 8, yy);
      ctx.fillStyle = e.color;
      ctx.fillText(e.text, px(e.at[0]) + 8, yy);
      previous = yy;
    }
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
    for (const [summary, color, on] of [[sums.record, c.muted, this.showRecord], [sums.live, c.accent, this.live.length >= MIN_AVERAGE]]) {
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
