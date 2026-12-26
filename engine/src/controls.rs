//! The two controls. Each is `plain` with quotes taken away on some rule, so any difference from `plain`
//! comes from the quotes it did not post.

use std::collections::VecDeque;

use crate::config::Config;
use crate::events::{Ts, SECOND};
use crate::reason::Reason;
use crate::strategy::{plain, Decision, Strategy, View};

/// Quiet while the mid has moved more than a threshold in the last window: one volatility rule.
pub struct Calm {
    window: Ts,
    max_range_bp: f64,
    /// The mid at most once per 100 ms, oldest first. The newest sample from before the window stays, because
    /// a quiet pair's mid has not changed since it and still counts inside the window.
    samples: VecDeque<(Ts, f64)>,
    first: Option<Ts>,
    volatile: bool,
}

const SAMPLE_EVERY: Ts = SECOND / 10;

impl Calm {
    pub fn new(config: &Config) -> Calm {
        Calm {
            window: config.calm_window_us,
            max_range_bp: config.calm_max_range_bp,
            samples: VecDeque::new(),
            first: None,
            volatile: false,
        }
    }

    fn observe(&mut self, now: Ts, mid: f64) {
        if self.samples.back().is_some_and(|(at, _)| now < at + SAMPLE_EVERY) {
            return;
        }
        self.first.get_or_insert(now);
        self.samples.push_back((now, mid));
        while self.samples.get(1).is_some_and(|(at, _)| *at <= now - self.window) {
            self.samples.pop_front();
        }
        let (low, high) = self.samples.iter().fold((f64::MAX, f64::MIN), |(lo, hi), (_, m)| (lo.min(*m), hi.max(*m)));
        self.volatile = (high - low) / mid * 1e4 > self.max_range_bp;
    }

    /// True once the pair has been watched for a whole window.
    fn warm(&self, now: Ts) -> bool {
        self.first.is_some_and(|at| at + self.window <= now + SAMPLE_EVERY)
    }
}

impl Strategy for Calm {
    fn decide(&mut self, view: &View) -> Decision {
        let decision = plain(view);
        if let Some(mid) = view.book.mid() {
            self.observe(view.now, mid.to_f64());
        }
        if !decision.quotes() {
            return decision;
        }
        if !self.warm(view.now) {
            return Decision::none(Reason::WarmingUp);
        }
        if self.volatile {
            return Decision::none(Reason::VolatilityHigh);
        }
        decision
    }
}

/// Quotes in some ten-second blocks and not in others, by a draw that depends only on the seed, the pair and
/// the block, so cutting the tape anywhere gives the same answer.
pub struct Coin {
    seed: u64,
    pair: u64,
    share: f64,
}

const BLOCK: Ts = 10 * SECOND;

impl Coin {
    pub fn new(config: &Config, pair: usize) -> Coin {
        Coin { seed: config.seed, pair: pair as u64, share: config.coin_share }
    }

    fn draw(&self, block: i64) -> f64 {
        let mut x = self.seed
            ^ self.pair.wrapping_mul(0x9E37_79B9_7F4A_7C15)
            ^ (block as u64).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        x = (x ^ (x >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        x = (x ^ (x >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        x ^= x >> 31;
        (x >> 11) as f64 / (1u64 << 53) as f64
    }
}

impl Strategy for Coin {
    fn decide(&mut self, view: &View) -> Decision {
        let decision = plain(view);
        if decision.quotes() && self.draw(view.now.div_euclid(BLOCK)) >= self.share {
            return Decision::none(Reason::RandomPause);
        }
        decision
    }
}
