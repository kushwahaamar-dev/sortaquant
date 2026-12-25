//! The one decision clock. Receive time is cut into whole seconds and everything the brain knows is read once a
//! second from the last book and the trades of that second.

use crate::events::{Ts, SECOND};
use crate::math;

/// Seconds without a book update that are carried forward before the signals start over.
const MAX_SILENCE: Ts = 120 * SECOND;
const WINDOW: usize = 10;
/// Weights on trade flow halve every 30 seconds.
const FLOW_HALFLIFE_S: f64 = 30.0;

/// What one finished second looked like.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Second {
    /// The end of the second, in microseconds.
    pub end: Ts,
    /// Change of the mid over the second, in basis points.
    pub ret_bp: f64,
    /// Root of the mean squared one-second return over the last ten seconds, in basis points.
    pub rv10_bp: f64,
    pub spread_bp: f64,
    /// The mid at the end of the second.
    pub mid: f64,
    /// One-sided trade flow in standard deviations of balanced random flow. Positive means buyers are pushing.
    pub tox: f64,
    /// Seconds since the last restart, counting this one.
    pub age: u32,
    /// Increases each time the signals had to start over.
    pub segment: u32,
}

#[derive(Clone, Debug)]
pub struct Sampler {
    decay: f64,
    edge: Option<Ts>,
    mid: Option<f64>,
    spread_bp: f64,
    last_book: Ts,
    open_mid: Option<f64>,
    squares: [f64; WINDOW],
    age: u32,
    segment: u32,
    flow: f64,
    flow_var: f64,
    flow_now: f64,
    flow_var_now: f64,
}

impl Default for Sampler {
    fn default() -> Sampler {
        Sampler::new()
    }
}

impl Sampler {
    pub fn new() -> Sampler {
        Sampler {
            decay: math::exp(-std::f64::consts::LN_2 / FLOW_HALFLIFE_S),
            edge: None,
            mid: None,
            spread_bp: 0.0,
            last_book: 0,
            open_mid: None,
            squares: [0.0; WINDOW],
            age: 0,
            segment: 0,
            flow: 0.0,
            flow_var: 0.0,
            flow_now: 0.0,
            flow_var_now: 0.0,
        }
    }

    /// The book as of `ts`. Seconds that ended before `ts` are closed with the book as it was before this call.
    pub fn book(&mut self, ts: Ts, mid: f64, spread_bp: f64, out: &mut Vec<Second>) {
        self.advance(ts, out);
        if self.edge.is_none() {
            self.edge = Some((ts / SECOND + 1) * SECOND);
        }
        if self.open_mid.is_none() {
            self.open_mid = Some(mid);
        }
        self.mid = Some(mid);
        self.spread_bp = spread_bp;
        self.last_book = ts;
    }

    /// A trade of `notional` quote currency; `buyer_is_maker` means the seller was the one who hit the book.
    pub fn trade(&mut self, ts: Ts, notional: f64, buyer_is_maker: bool, out: &mut Vec<Second>) {
        self.advance(ts, out);
        self.flow_now += if buyer_is_maker { -notional } else { notional };
        self.flow_var_now += notional * notional;
    }

    pub fn advance(&mut self, ts: Ts, out: &mut Vec<Second>) {
        while let Some(edge) = self.edge.filter(|&e| e <= ts) {
            if edge - self.last_book > MAX_SILENCE {
                self.restart();
                self.edge = Some((ts / SECOND + 1) * SECOND);
                return;
            }
            let (Some(mid), Some(open)) = (self.mid, self.open_mid) else {
                self.edge = Some(edge + SECOND);
                continue;
            };
            let ret_bp = (mid - open) / open * 1e4;
            self.squares[self.age as usize % WINDOW] = ret_bp * ret_bp;
            self.age += 1;
            self.flow = self.flow * self.decay + self.flow_now;
            self.flow_var = self.flow_var * self.decay * self.decay + self.flow_var_now;
            self.flow_now = 0.0;
            self.flow_var_now = 0.0;
            let seen = (self.age as usize).min(WINDOW);
            let mean_square = self.squares[..seen.min(WINDOW)].iter().sum::<f64>() / seen as f64;
            out.push(Second {
                end: edge,
                ret_bp,
                rv10_bp: mean_square.sqrt(),
                spread_bp: self.spread_bp,
                mid,
                tox: if self.flow_var > 0.0 { self.flow / self.flow_var.sqrt() } else { 0.0 },
                age: self.age,
                segment: self.segment,
            });
            self.open_mid = Some(mid);
            self.edge = Some(edge + SECOND);
        }
    }

    fn restart(&mut self) {
        let segment = self.segment + 1;
        *self = Sampler::new();
        self.segment = segment;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run(steps: &[(Ts, f64)]) -> Vec<Second> {
        let mut sampler = Sampler::new();
        let mut out = Vec::new();
        for &(ts, mid) in steps {
            sampler.book(ts, mid, 1.0, &mut out);
        }
        out
    }

    #[test]
    fn a_second_closes_with_the_book_from_before_the_edge() {
        let out = run(&[(500_000, 100.0), (900_000, 101.0), (1_000_000, 200.0), (2_100_000, 200.0)]);
        assert_eq!(out.len(), 2);
        assert_eq!(out[0].end, 1_000_000);
        assert!((out[0].ret_bp - 100.0).abs() < 1e-9, "{}", out[0].ret_bp);
        assert!((out[1].ret_bp - (200.0 - 101.0) / 101.0 * 1e4).abs() < 1e-6);
    }

    #[test]
    fn quiet_seconds_carry_the_last_book_forward() {
        let out = run(&[(500_000, 100.0), (4_500_000, 100.0)]);
        assert_eq!(out.iter().map(|s| s.end).collect::<Vec<_>>(), [1_000_000, 2_000_000, 3_000_000, 4_000_000]);
        assert!(out.iter().all(|s| s.ret_bp == 0.0));
        assert_eq!(out[3].age, 4);
    }

    #[test]
    fn a_long_silence_starts_the_signals_over() {
        let out = run(&[(500_000, 100.0), (2_000_000, 100.0), (400 * SECOND, 100.0), (402 * SECOND, 100.0)]);
        let last = out.last().unwrap();
        assert_eq!(last.segment, 1);
        assert_eq!(last.age, 2);
        assert!(out.iter().filter(|s| s.segment == 0).count() <= 122);
    }

    #[test]
    fn flow_is_zero_for_balanced_trades_and_large_for_one_sided_ones() {
        let mut sampler = Sampler::new();
        let mut out = Vec::new();
        sampler.book(0, 100.0, 1.0, &mut out);
        for i in 1..=40 {
            sampler.trade(i * 100_000, 10.0, true, &mut out);
        }
        sampler.advance(5 * SECOND, &mut out);
        let sellers = out.last().unwrap().tox;
        assert!(sellers < -5.0, "{sellers}");
        let mut sampler = Sampler::new();
        let mut out = Vec::new();
        sampler.book(0, 100.0, 1.0, &mut out);
        for i in 1..=40 {
            sampler.trade(i * 100_000, 10.0, i % 2 == 0, &mut out);
        }
        sampler.advance(5 * SECOND, &mut out);
        assert!(out.last().unwrap().tox.abs() < 1.0);
    }
}
