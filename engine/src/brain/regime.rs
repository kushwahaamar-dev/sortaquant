//! The brain's signals for one pair, updated once per finished second.

use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};

use super::bocpd::Bocpd;
use super::hmm::{FitInfo, Hmm, Obs, STATES};
use super::sampler::Second;
use crate::math;

/// Seconds a pair needs after a restart before any signal is trusted.
pub const WARM_SECONDS: u32 = 60;
/// An alarm keeps the gate shut for this many seconds.
pub const ALARM_HOLD: u32 = 10;
/// Flow of this many standard deviations or more counts as toxic.
pub const TOXIC_FLOW: f64 = 3.0;
pub const HAZARD: f64 = 1.0 / 120.0;
pub const PRIOR: (f64, f64, f64, f64) = (0.0, 0.1, 2.0, 2.0);
const SIGMA_HALFLIFE_S: f64 = 60.0;

/// Typical values for one pair in the fitting hours. The signals are measured in these units.
#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct PairScale {
    /// Median ten-second realised volatility, in basis points.
    pub vol_bp: f64,
    /// Median spread, in basis points.
    pub spread_bp: f64,
}

/// Which signals shut the gate. Set from the information test, not fitted.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct Gate {
    pub stressed_state: bool,
    pub change_point: bool,
    pub toxicity: bool,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct FitRecord {
    /// Receive time window of the lines used, in microseconds: from (included) to (excluded).
    pub from_us: i64,
    pub to_us: i64,
    pub lines: u64,
    /// SHA-256 of those lines, each followed by a newline, in file order.
    pub data_sha256: String,
    pub engine_commit: String,
    pub pairs_used: u32,
    pub hmm: FitInfo,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Params {
    pub fit: FitRecord,
    pub hmm: Hmm,
    pub default_scale: PairScale,
    pub pairs: BTreeMap<String, PairScale>,
    pub gate: Gate,
}

impl Params {
    pub fn scale_of(&self, symbol: &str) -> PairScale {
        self.pairs.get(symbol).copied().unwrap_or(self.default_scale)
    }
}

/// The three numbers the hidden Markov model sees each second.
pub fn observation(second: &Second, scale: PairScale) -> Obs {
    let vol = second.rv10_bp.max(0.1 * scale.vol_bp);
    [
        math::ln(vol / scale.vol_bp),
        math::ln(second.spread_bp.max(1e-6) / scale.spread_bp),
        math::ln(1.0 + second.tox.abs().min(10.0)),
    ]
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Signals {
    pub warm: bool,
    /// The second's return divided by the volatility estimate from before it.
    pub z: f64,
    /// Probability that the last change point was at most four seconds ago.
    pub cp_mass: f64,
    pub alarm_started: bool,
    /// Seconds since the change-point mass last crossed one half upward.
    pub since_alarm: u32,
    /// Probability of each hidden state: calm, active, stressed.
    pub belief: [f64; STATES],
    pub tox: f64,
}

#[derive(Clone, Debug)]
pub struct Regime {
    hmm: Hmm,
    scale: PairScale,
    decay: f64,
    sigma2: f64,
    bocpd: Bocpd,
    belief: Option<[f64; STATES]>,
    in_alarm: bool,
    since_alarm: u32,
    segment: u32,
}

impl Regime {
    pub fn new(hmm: Hmm, scale: PairScale) -> Regime {
        Regime {
            hmm,
            scale,
            decay: math::exp(-std::f64::consts::LN_2 / SIGMA_HALFLIFE_S),
            sigma2: scale.vol_bp * scale.vol_bp * 0.25,
            bocpd: Bocpd::new(HAZARD, PRIOR),
            belief: None,
            in_alarm: false,
            since_alarm: u32::MAX,
            segment: 0,
        }
    }

    fn sigma_floor(&self) -> f64 {
        0.25 * self.scale.spread_bp
    }

    pub fn step(&mut self, second: &Second) -> Signals {
        if second.segment != self.segment {
            self.segment = second.segment;
            self.bocpd.reset();
            self.belief = None;
            self.in_alarm = false;
            self.since_alarm = u32::MAX;
            self.sigma2 = self.scale.vol_bp * self.scale.vol_bp * 0.25;
        }
        let sigma = self.sigma2.sqrt().max(self.sigma_floor());
        let z = second.ret_bp / sigma;
        self.sigma2 = self.decay * self.sigma2 + (1.0 - self.decay) * second.ret_bp * second.ret_bp;
        let cp_mass = self.bocpd.update(z);
        let belief = self.hmm.filter(self.belief.as_ref(), &observation(second, self.scale));
        self.belief = Some(belief);
        let warm = second.age >= WARM_SECONDS;
        let alarm_started = warm && cp_mass >= 0.5 && !self.in_alarm;
        self.in_alarm = warm && cp_mass >= 0.5;
        if alarm_started {
            self.since_alarm = 0;
        } else {
            self.since_alarm = self.since_alarm.saturating_add(1);
        }
        Signals { warm, z, cp_mass, alarm_started, since_alarm: self.since_alarm, belief, tox: second.tox }
    }
}

impl Signals {
    /// Whether the signals the gate listens to say stay out.
    pub fn unsafe_to_quote(&self, gate: Gate) -> bool {
        (gate.stressed_state && self.belief[STATES - 1] >= 0.5)
            || (gate.change_point && self.since_alarm < ALARM_HOLD)
            || (gate.toxicity && self.tox.abs() >= TOXIC_FLOW)
    }
}
