//! What the engine is fed. Times are microseconds since the epoch, taken from the
//! local receive time written by the recorder, so one clock orders everything.

use serde::{Deserialize, Serialize};

use crate::fixed::Fx;

pub type Ts = i64;

pub const SECOND: Ts = 1_000_000;
pub const MINUTE: Ts = 60 * SECOND;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize, schemars::JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Venue {
    /// Binance.US, where the robot trades.
    Us,
    /// Binance.com, where the leading price is read.
    Com,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Level {
    pub px: Fx,
    pub qty: Fx,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Event {
    /// The twenty best levels on each side. `pair` indexes the instrument list.
    Depth { ts: Ts, pair: usize, bids: Vec<Level>, asks: Vec<Level> },
    /// The best bid and offer, which arrives more often than a depth frame.
    Bbo { ts: Ts, pair: usize, bid: Level, ask: Level },
    /// One trade. Ids count up by one, so a hole means lost messages.
    Trade { ts: Ts, pair: usize, id: u64, px: Fx, qty: Fx, buyer_is_maker: bool },
    /// The best bid and offer of a leader symbol on Binance.com.
    Leader { ts: Ts, leader: usize, bid: Fx, ask: Fx },
    /// The connection to a venue was lost or (re)opened.
    Gap { ts: Ts, venue: Venue, reason: String },
    /// The clock moved on with no message.
    Tick { ts: Ts },
}

impl Event {
    pub fn ts(&self) -> Ts {
        match self {
            Event::Depth { ts, .. }
            | Event::Bbo { ts, .. }
            | Event::Trade { ts, .. }
            | Event::Leader { ts, .. }
            | Event::Gap { ts, .. }
            | Event::Tick { ts } => *ts,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize, schemars::JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Side {
    Buy,
    Sell,
}

impl Side {
    /// +1 for a buy, -1 for a sell.
    pub fn sign(self) -> i64 {
        match self {
            Side::Buy => 1,
            Side::Sell => -1,
        }
    }
}
