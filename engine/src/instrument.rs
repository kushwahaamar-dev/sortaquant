//! Tick, lot and minimum order per pair, from the exchange's own list.

use std::collections::HashMap;

use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use crate::error::{Error, Result};
use crate::fixed::Fx;

const EMBEDDED: &str = include_str!("../data/instruments-2026-12-25.json");

/// The fee group the exchange puts a pair in from 15 January 2027.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum FeeClass {
    Stablecoin,
    Bitcoin,
    Major,
    Other,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Instrument {
    pub symbol: String,
    pub base: String,
    pub quote: String,
    pub tick: Fx,
    pub lot: Fx,
    pub min_qty: Fx,
    pub min_notional: Fx,
    pub fee_class: FeeClass,
    /// The Binance.com symbol whose price moves first, when there is one.
    pub leader: Option<String>,
}

#[derive(Deserialize)]
struct File {
    fetched: String,
    instruments: Vec<Instrument>,
}

#[derive(Debug)]
pub struct Instruments {
    pub fetched: String,
    pub list: Vec<Instrument>,
    by_stream: HashMap<String, usize>,
    leaders: Vec<String>,
    leader_by_stream: HashMap<String, usize>,
    /// For every pair, the index of its leader in `leaders`.
    pub leader_of: Vec<Option<usize>>,
}

impl Instruments {
    pub fn from_json(text: &str) -> Result<Instruments> {
        let file: File = serde_json::from_str(text).map_err(|e| Error::Parse(e.to_string()))?;
        let mut leaders: Vec<String> = Vec::new();
        let mut leader_of = Vec::new();
        for instrument in &file.instruments {
            leader_of.push(instrument.leader.as_ref().map(|name| {
                leaders.iter().position(|l| l == name).unwrap_or_else(|| {
                    leaders.push(name.clone());
                    leaders.len() - 1
                })
            }));
        }
        let lower = |s: &str| s.to_ascii_lowercase();
        let by_stream = file.instruments.iter().enumerate().map(|(i, x)| (lower(&x.symbol), i)).collect();
        let leader_by_stream = leaders.iter().enumerate().map(|(i, name)| (lower(name), i)).collect();
        Ok(Instruments {
            fetched: file.fetched,
            list: file.instruments,
            by_stream,
            leaders,
            leader_by_stream,
            leader_of,
        })
    }

    /// The 36 pairs fetched on 2026-12-25.
    pub fn embedded() -> Instruments {
        Instruments::from_json(EMBEDDED).expect("the embedded instrument list is valid")
    }

    /// Looks a pair up by the lowercase symbol used in stream names.
    pub fn pair_by_stream(&self, symbol: &str) -> Option<usize> {
        self.by_stream.get(symbol).copied()
    }

    pub fn leader_by_stream(&self, symbol: &str) -> Option<usize> {
        self.leader_by_stream.get(symbol).copied()
    }

    pub fn leader_count(&self) -> usize {
        self.leaders.len()
    }

    pub fn pair_by_symbol(&self, symbol: &str) -> Option<usize> {
        self.list.iter().position(|x| x.symbol == symbol)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn embedded_list_has_the_36_pairs() {
        let instruments = Instruments::embedded();
        assert_eq!(instruments.list.len(), 36);
        assert_eq!(instruments.fetched, "2026-12-25");
        let btc = instruments.pair_by_symbol("BTCUSD").unwrap();
        assert_eq!(instruments.list[btc].tick, Fx::parse("0.01").unwrap());
        assert_eq!(instruments.pair_by_stream("btcusd"), Some(btc));
        assert!(instruments.leader_of[btc].is_some());
    }

    #[test]
    fn pairs_without_a_leader_are_the_stablecoins_and_hype() {
        let instruments = Instruments::embedded();
        let without: Vec<&str> =
            instruments.list.iter().filter(|x| x.leader.is_none()).map(|x| x.symbol.as_str()).collect();
        assert_eq!(without, ["HYPEUSD", "USDTUSD", "USDCUSD", "USDCUSDT"]);
    }
}
