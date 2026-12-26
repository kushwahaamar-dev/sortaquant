//! The session file: what one run of the engine wrote down. Version 1.
//! It holds results and aggregates only, no raw market data.

use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use crate::config::Config;
use crate::events::{Side, Ts, Venue, MINUTE, SECOND};
use crate::fixed::Fx;
use crate::reason::Reason;

pub const FORMAT: &str = "sortaquant-session";
pub const VERSION: u32 = 1;

/// How long after a fill the price is compared with the fill price: 100 ms, 1 s, 5 s, 30 s, 5 min.
pub const MARKOUT_HORIZONS_US: [Ts; 5] = [SECOND / 10, SECOND, 5 * SECOND, 30 * SECOND, 5 * MINUTE];

#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct SessionResult {
    /// Always "sortaquant-session".
    pub format: String,
    pub version: u32,
    /// Hash of the code that produced this file (a git commit).
    pub code_hash: String,
    pub engine_version: String,
    pub config: Config,
    /// SHA-256 of the configuration.
    pub config_hash: String,
    /// Date of the instrument list used.
    pub instruments_fetched: String,
    /// First and last event time, microseconds since the epoch.
    pub start_us: Ts,
    pub end_us: Ts,
    pub markout_horizons_us: [Ts; 5],
    pub pairs: Vec<PairResult>,
    pub fills: Vec<FillRow>,
    pub minutes: Vec<MinuteRow>,
    pub feed: Vec<FeedRow>,
    /// Lines that could not be read and were skipped.
    pub bad_lines: u64,
}

/// Money amounts are decimal strings in the pair's quote currency.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct PairResult {
    pub symbol: String,
    pub maker_fills: u32,
    /// Fill rows of kind `unwind`: one per price level taken.
    pub unwind_fills: u32,
    pub maker_fee_quote: String,
    pub taker_fee_quote: String,
    /// Cash received minus cash paid minus fees, kept separately from any attribution.
    pub cash_quote: String,
    /// Base currency still held at the end.
    pub position: Fx,
    /// What the position would bring in if sold into the visible book at the end, after the taker fee.
    pub closing_value_quote: String,
    /// cash_quote plus closing_value_quote.
    pub net_quote: String,
    /// Trade ids missing from the tape.
    pub trade_id_holes: u64,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum FillKind {
    /// A resting order was hit.
    Maker,
    /// The robot sold or bought back its inventory by taking from the book.
    Unwind,
}

/// A virtual fill. Markouts are in basis points, positive when the price moved in the robot's favour.
/// `markout_own_bp` compares the pair's own mid with the fill price; `markout_leader_bp` is how far the
/// leading price on Binance.com moved since the fill. Null where the horizon was not reached or no price was known.
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct FillRow {
    pub pair: String,
    pub t_us: Ts,
    pub side: Side,
    pub kind: FillKind,
    pub price: Fx,
    pub qty: Fx,
    /// Maker fills only: the trade that filled the order printed beyond its price, not at it. Such a fill was the
    /// order being left behind by a price that had already moved away.
    #[serde(default)]
    pub through: bool,
    pub fee_quote: String,
    pub position_after: Fx,
    pub markout_own_bp: [Option<f64>; 5],
    pub markout_leader_bp: [Option<f64>; 5],
}

/// One pair in one UTC minute (the first and last may be short).
#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct MinuteRow {
    pub pair: String,
    pub minute_us: Ts,
    /// Microseconds an order was resting on each side.
    pub bid_quote_us: Ts,
    pub ask_quote_us: Ts,
    /// Microseconds the depth feed counted as lost.
    pub stale_us: Ts,
    pub orders_sent: u32,
    /// Times the account's order limits turned a new order away. A retry on the next event counts again.
    #[serde(default)]
    pub orders_refused: u32,
    pub maker_fills: u32,
    pub unwind_fills: u32,
    pub position_end: Fx,
    pub mid_close: Option<Fx>,
    /// The strategy's reason at the end of the minute.
    pub reason: Reason,
}

#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct GapRow {
    pub t_us: Ts,
    pub reason: String,
}

#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct FeedRow {
    pub venue: Venue,
    pub messages: u64,
    pub gaps: Vec<GapRow>,
    /// The longest time between two messages from this venue.
    pub longest_silence_us: Ts,
}
