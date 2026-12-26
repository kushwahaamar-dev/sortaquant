//! Everything that changes a result and is not the tape. It goes into the session file whole, and its hash too.

use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

use crate::error::{Error, Result};
use crate::events::{Ts, SECOND};
use crate::fixed::Fx;
use crate::instrument::FeeClass;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum StrategyKind {
    /// Join the best price on both sides.
    Plain,
    /// Plain, but pull or move a quote when the leading price has moved past it.
    Leader,
    /// Plain, gated by the regime signals.
    Brain,
    /// Plain, quiet when one volatility measure is above a threshold.
    Calm,
    /// Plain, but quoting at random for the same share of the time as the brain.
    Coin,
}

/// How far back in the queue an order is assumed to sit. All three are bounds on fills, not on profit.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum QueueRule {
    /// Any trade at or through the price fills the order.
    Touch,
    /// The visible size ahead shrinks in proportion when the book shrinks.
    ProRata,
    /// The size ahead can only fall through trades, and never to less than what the book shows at the price.
    Strict,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum FeeSeason {
    /// Until 15 January 2027: makers pay nothing, takers 0.02 %, on every pair.
    MakingIsFree,
    /// From 15 January 2027, lowest volume tier.
    January2027,
}

pub const FEE_SOURCES: [&str; 2] = [
    "https://www.binance.us/fees",
    "https://support.binance.us/en/articles/19013181-updates-to-advanced-spot-trading-fees-effective-january-15-2027",
];

impl FeeSeason {
    /// Maker and taker fee in parts per million of the traded amount.
    pub fn rates_ppm(self, class: FeeClass) -> (i64, i64) {
        match (self, class) {
            (FeeSeason::MakingIsFree, _) => (0, 200),
            (FeeSeason::January2027, FeeClass::Stablecoin) => (0, 0),
            (FeeSeason::January2027, FeeClass::Bitcoin) => (150, 250),
            (FeeSeason::January2027, FeeClass::Major) => (2500, 4000),
            (FeeSeason::January2027, FeeClass::Other) => (5000, 9000),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields, default)]
pub struct Config {
    pub strategy: StrategyKind,
    pub queue_rule: QueueRule,
    pub fees: FeeSeason,
    /// Delay between a decision and the exchange acting on it, in microseconds.
    pub latency_us: Ts,
    /// Size of each quote, in units of the quote currency.
    pub order_quote: Fx,
    /// The most it may hold, in the same units. A position within half an order of this is sold (or bought) back
    /// in full as a taker.
    pub cap_quote: Fx,
    /// A pair with no depth frame for this long is treated as having lost its feed.
    pub stale_after_us: Ts,
    /// Seeds the coin strategy's draws. Nothing else in the engine is random.
    pub seed: u64,
    /// The calm strategy looks at the mid over this long.
    pub calm_window_us: Ts,
    /// The calm strategy stays out while the mid has moved more than this many basis points, highest to lowest,
    /// inside the window.
    pub calm_max_range_bp: f64,
    /// The coin strategy quotes for this share of the time, between 0 and 1, in blocks of ten seconds.
    pub coin_share: f64,
    /// For the leader strategy: how far past a quote, in basis points, the leading price's fair value may go before
    /// the quote is moved. Zero means moved as soon as fair value is on the wrong side of it.
    #[serde(skip_serializing_if = "is_default_edge")]
    pub leader_edge_bp: f64,
    /// New orders the account may send in any 10 seconds, all pairs together. Binance.US allows 100.
    pub orders_per_10s: u32,
    /// New orders the account may send in any 24 hours, all pairs together. Binance.US allows 200,000.
    pub orders_per_day: u32,
    /// Pairs to trade, by symbol. Empty means all 36.
    pub pairs: Vec<String>,
}

pub const DEFAULT_EDGE_BP: f64 = 0.0;

fn is_default_edge(edge: &f64) -> bool {
    *edge == DEFAULT_EDGE_BP
}

impl Default for Config {
    fn default() -> Config {
        Config {
            strategy: StrategyKind::Plain,
            queue_rule: QueueRule::Strict,
            fees: FeeSeason::MakingIsFree,
            latency_us: 100_000,
            order_quote: Fx(50 * crate::fixed::SCALE),
            cap_quote: Fx(100 * crate::fixed::SCALE),
            stale_after_us: 2 * SECOND,
            seed: 0,
            calm_window_us: 10 * SECOND,
            calm_max_range_bp: 2.0,
            coin_share: 0.5,
            leader_edge_bp: DEFAULT_EDGE_BP,
            orders_per_10s: 100,
            orders_per_day: 200_000,
            pairs: Vec::new(),
        }
    }
}

impl Config {
    pub fn from_json(text: &str) -> Result<Config> {
        let config: Config = serde_json::from_str(text).map_err(|e| Error::Config(e.to_string()))?;
        config.validate()?;
        Ok(config)
    }

    pub fn validate(&self) -> Result<()> {
        let fail = |text: &str| Err(Error::Config(text.to_string()));
        if self.latency_us < 0 {
            return fail("latency_us cannot be negative");
        }
        if self.order_quote <= Fx::ZERO {
            return fail("order_quote must be positive");
        }
        if self.cap_quote < self.order_quote {
            return fail("cap_quote must be at least one order");
        }
        if !(0.0..=100.0).contains(&self.leader_edge_bp) {
            return fail("leader_edge_bp must be between 0 and 100");
        }
        if self.orders_per_10s == 0 || self.orders_per_day == 0 {
            return fail("the order limits must allow at least one order");
        }
        if self.stale_after_us <= 0 {
            return fail("stale_after_us must be positive");
        }
        if self.calm_window_us <= 0 || self.calm_max_range_bp.is_nan() || self.calm_max_range_bp < 0.0 {
            return fail("calm_window_us must be positive and calm_max_range_bp cannot be negative");
        }
        if !(0.0..=1.0).contains(&self.coin_share) {
            return fail("coin_share must be between 0 and 1");
        }
        Ok(())
    }

    /// SHA-256 of the configuration as written into the session file.
    pub fn hash(&self) -> String {
        let text = serde_json::to_string(self).expect("a configuration always serializes");
        Sha256::digest(text.as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn empty_json_gives_the_defaults() {
        assert_eq!(Config::from_json("{}").unwrap(), Config::default());
    }

    #[test]
    fn unknown_fields_and_bad_values_are_refused() {
        assert!(Config::from_json(r#"{"latncy_us": 5}"#).is_err());
        assert!(Config::from_json(r#"{"latency_us": -1}"#).is_err());
        assert!(Config::from_json(r#"{"order_quote": "50", "cap_quote": "10"}"#).is_err());
    }

    #[test]
    fn any_change_changes_the_hash() {
        let a = Config::default();
        let b = Config { latency_us: 1, ..Config::default() };
        assert_eq!(a.hash(), Config::default().hash());
        assert_ne!(a.hash(), b.hash());
        assert_eq!(a.hash().len(), 64);
    }

    #[test]
    fn january_fees_follow_the_notice() {
        assert_eq!(FeeSeason::January2027.rates_ppm(FeeClass::Bitcoin), (150, 250));
        assert_eq!(FeeSeason::January2027.rates_ppm(FeeClass::Major), (2500, 4000));
        assert_eq!(FeeSeason::January2027.rates_ppm(FeeClass::Other), (5000, 9000));
        assert_eq!(FeeSeason::January2027.rates_ppm(FeeClass::Stablecoin), (0, 0));
        assert_eq!(FeeSeason::MakingIsFree.rates_ppm(FeeClass::Other), (0, 200));
    }
}
