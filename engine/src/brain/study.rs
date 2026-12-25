//! Fitting the brain on declared hours of tape, and writing out what its signals did, second by second.
//! Both walk the recorded Binance.US lines and run the same `Sampler` and `Regime` the strategy runs.

use sha2::{Digest, Sha256};

use super::bocpd::Bocpd;
use super::hmm::{Hmm, Obs};
use super::regime::{self, observation, FitRecord, Gate, PairScale, Params, Regime, Signals, WARM_SECONDS};
use super::sampler::{Sampler, Second};
use crate::book::Book;
use crate::error::{Error, Result};
use crate::events::{Event, Side, Ts, Venue};
use crate::instrument::Instruments;
use crate::tape::{self, LineSource};

/// Pairs with fewer warm seconds than this in the fitting hours are not given a scale of their own.
const MIN_SECONDS: usize = 300;
/// Pairs whose median ten-second volatility in the fitting hours is below this (in basis points) hardly ever move,
/// so there is no regime to learn from them. They are left out of the fit and take the default scale.
const MIN_VOL_BP: f64 = 0.05;
const MAX_ITERATIONS: u32 = 100;

/// The receive time of a recorded line, in microseconds, read without parsing the rest.
fn line_time(line: &str) -> Option<Ts> {
    let rest = line.split_once("\"r\":")?.1.trim_start();
    let digits: String = rest.chars().take_while(char::is_ascii_digit).collect();
    digits.parse::<i64>().ok().map(|ns| ns / 1000)
}

/// What a pair's feed needs to keep: its book and its clock.
struct PairFeed {
    book: Book,
    sampler: Sampler,
}

impl PairFeed {
    fn new() -> PairFeed {
        PairFeed { book: Book::default(), sampler: Sampler::new() }
    }

    /// Feeds one event of Binance.US and appends the seconds it finished.
    fn on_event(&mut self, event: &Event, out: &mut Vec<Second>) {
        match event {
            Event::Depth { ts, bids, asks, .. } => {
                self.book.apply_depth(*ts, bids.clone(), asks.clone());
                self.sample(*ts, out);
            }
            Event::Bbo { ts, bid, ask, .. } => {
                self.book.apply_bbo(*ts, *bid, *ask);
                self.sample(*ts, out);
            }
            Event::Trade { ts, px, qty, buyer_is_maker, .. } => {
                self.sampler.trade(*ts, px.to_f64() * qty.to_f64(), *buyer_is_maker, out);
            }
            _ => {}
        }
    }

    fn sample(&mut self, ts: Ts, out: &mut Vec<Second>) {
        if let (Some(bid), Some(ask), Some(mid)) =
            (self.book.best(Side::Buy), self.book.best(Side::Sell), self.book.mid())
        {
            let mid = mid.to_f64();
            self.sampler.book(ts, mid, (ask.px.to_f64() - bid.px.to_f64()) / mid * 1e4, out);
        }
    }
}

/// The lines of a source received in `[from, to)`, each also shown to `each_line`.
struct Window<'a, L, F> {
    lines: L,
    from: Ts,
    to: Ts,
    started: bool,
    copy: String,
    each_line: &'a mut F,
}

impl<L: LineSource, F: FnMut(&str)> LineSource for Window<'_, L, F> {
    fn next_line(&mut self) -> Option<&str> {
        loop {
            let line = self.lines.next_line()?;
            let time = line_time(line);
            if !self.started && time.is_none_or(|t| t < self.from) {
                continue;
            }
            if time.is_some_and(|t| t >= self.to) {
                return None;
            }
            self.started = true;
            self.copy.clear();
            self.copy.push_str(line);
            break;
        }
        (self.each_line)(&self.copy);
        Some(&self.copy)
    }
}

/// Runs Binance.US lines in `[from, to)` through the clock of every pair. `seen` gets each finished second.
fn walk<L: LineSource>(
    lines: L,
    from: Ts,
    to: Ts,
    mut seen: impl FnMut(usize, &Second),
    mut each_line: impl FnMut(&str),
) -> usize {
    let instruments = Instruments::embedded();
    let mut feeds: Vec<PairFeed> = (0..instruments.list.len()).map(|_| PairFeed::new()).collect();
    let inside = Window { lines, from, to, started: false, copy: String::new(), each_line: &mut each_line };
    let mut used = 0;
    let mut out = Vec::new();
    for item in tape::merge(vec![(Venue::Us, inside)], &instruments) {
        let Ok(event) = item else { continue };
        used += 1;
        let pair = match &event {
            Event::Depth { pair, .. } | Event::Bbo { pair, .. } | Event::Trade { pair, .. } => *pair,
            _ => continue,
        };
        out.clear();
        feeds[pair].on_event(&event, &mut out);
        for second in &out {
            seen(pair, second);
        }
    }
    used
}

fn median(mut values: Vec<f64>) -> f64 {
    values.sort_by(f64::total_cmp);
    values[values.len() / 2]
}

/// Fits the hidden Markov model and the per-pair scales on the lines received in `[from_us, to_us)`.
/// The gate starts shut-off everywhere; the information test decides which signals open it.
pub fn fit<L: LineSource>(lines: L, from_us: Ts, to_us: Ts, engine_commit: &str) -> Result<Params> {
    let instruments = Instruments::embedded();
    let mut raw: Vec<Vec<Second>> = vec![Vec::new(); instruments.list.len()];
    let mut hasher = Sha256::new();
    let mut count = 0u64;
    walk(
        lines,
        from_us,
        to_us,
        |pair, second| {
            if second.age >= WARM_SECONDS {
                raw[pair].push(*second);
            }
        },
        |line| {
            hasher.update(line.as_bytes());
            hasher.update(b"\n");
            count += 1;
        },
    );
    let mut pairs = std::collections::BTreeMap::new();
    for (pair, seconds) in raw.iter().enumerate() {
        if seconds.len() < MIN_SECONDS {
            continue;
        }
        let vol_bp = median(seconds.iter().map(|s| s.rv10_bp).collect());
        if vol_bp >= MIN_VOL_BP {
            let spread_bp = median(seconds.iter().map(|s| s.spread_bp).collect()).max(1e-4);
            pairs.insert(instruments.list[pair].symbol.clone(), PairScale { vol_bp, spread_bp });
        }
    }
    if pairs.is_empty() {
        return Err(Error::Config("no pair has enough seconds in the fitting window".into()));
    }
    let default_scale = PairScale {
        vol_bp: median(pairs.values().map(|s| s.vol_bp).collect()),
        spread_bp: median(pairs.values().map(|s| s.spread_bp).collect()),
    };
    let mut sequences: Vec<Vec<Obs>> = Vec::new();
    for (pair, seconds) in raw.iter().enumerate() {
        let Some(&scale) = pairs.get(&instruments.list[pair].symbol) else { continue };
        let mut last_segment = None;
        for second in seconds {
            if last_segment != Some(second.segment) {
                sequences.push(Vec::new());
                last_segment = Some(second.segment);
            }
            if let Some(sequence) = sequences.last_mut() {
                sequence.push(observation(second, scale));
            }
        }
    }
    let (hmm, info) = Hmm::fit(&sequences, MAX_ITERATIONS);
    let digest = hasher.finalize().iter().map(|b| format!("{b:02x}")).collect();
    Ok(Params {
        fit: FitRecord {
            from_us,
            to_us,
            lines: count,
            data_sha256: digest,
            engine_commit: engine_commit.to_string(),
            pairs_used: pairs.len() as u32,
            hmm: info,
        },
        hmm,
        default_scale,
        pairs,
        gate: Gate::default(),
    })
}

/// One second of one pair, with everything the brain computed from it.
#[derive(Clone, Debug)]
pub struct TraceRow {
    pub symbol: String,
    pub second: Second,
    pub signals: Signals,
}

/// Runs the brain's signals over Binance.US lines received in `[from_us, to_us)` and returns every warm second.
/// Start `from_us` a minute before the time you want to look at, so the signals are warm when it arrives.
pub fn trace<L: LineSource>(lines: L, from_us: Ts, to_us: Ts, params: &Params) -> Vec<TraceRow> {
    let instruments = Instruments::embedded();
    let mut regimes: Vec<Option<Regime>> = (0..instruments.list.len()).map(|_| None).collect();
    let mut rows = Vec::new();
    walk(
        lines,
        from_us,
        to_us,
        |pair, second| {
            let symbol = &instruments.list[pair].symbol;
            let regime = regimes[pair].get_or_insert_with(|| Regime::new(params.hmm.clone(), params.scale_of(symbol)));
            let signals = regime.step(second);
            if signals.warm {
                rows.push(TraceRow { symbol: symbol.clone(), second: *second, signals });
            }
        },
        |_| {},
    );
    rows
}

/// A small deterministic generator for the synthetic checks.
struct Noise(u64);

impl Noise {
    fn uniform(&mut self) -> f64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 11) as f64 / (1u64 << 53) as f64
    }

    fn normal(&mut self) -> f64 {
        let (u, v) = (self.uniform().max(1e-12), self.uniform());
        (-2.0 * crate::math::ln(u)).sqrt() * (2.0 * std::f64::consts::PI * v).cos()
    }

    /// Student t with four degrees of freedom, scaled to unit variance: the fat tails real one-second returns have.
    fn fat(&mut self) -> f64 {
        let chi: f64 = (0..4).map(|_| self.normal()).map(|n| n * n).sum();
        self.normal() / (chi / 4.0).sqrt() / std::f64::consts::SQRT_2
    }
}

/// Alarm starts per hour on calm synthetic returns, over `hours` independent hours.
pub fn synthetic_calm_alarms(hours: u32, seed: u64) -> f64 {
    let mut noise = Noise(seed.max(1));
    let mut starts = 0u32;
    for _ in 0..hours {
        let mut model = Bocpd::new(regime::HAZARD, regime::PRIOR);
        let mut high = false;
        for t in 0..3600u32 {
            let mass = model.update(noise.fat());
            let now = mass >= 0.5;
            if t >= WARM_SECONDS && now && !high {
                starts += 1;
            }
            high = now;
        }
    }
    f64::from(starts) / f64::from(hours)
}

/// The share of trials in which an alarm starts within three seconds of a step of `size` standard deviations
/// added to calm synthetic returns at a random time after the first ten minutes.
pub fn synthetic_jump_reaction(size: f64, trials: u32, seed: u64) -> f64 {
    let mut noise = Noise(seed.max(1));
    let mut hits = 0u32;
    for _ in 0..trials {
        let mut model = Bocpd::new(regime::HAZARD, regime::PRIOR);
        let at = 600 + (noise.uniform() * 600.0) as u32;
        let sign = if noise.uniform() < 0.5 { -1.0 } else { 1.0 };
        let mut high = false;
        let mut hit = false;
        for t in 0..at + 4 {
            let x = noise.fat() + if t == at { sign * size } else { 0.0 };
            let now = model.update(x) >= 0.5;
            if t >= at && now && !high {
                hit = true;
            }
            high = now;
        }
        hits += u32::from(hit);
    }
    f64::from(hits) / f64::from(trials)
}
