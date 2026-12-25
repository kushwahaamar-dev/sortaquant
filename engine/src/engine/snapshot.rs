//! A read-only look at one pair while a session runs, for the web page. It changes nothing.

use serde::Serialize;

use super::{Engine, Order};
use crate::events::{Side, Ts};
use crate::fixed::{decimal, Fx};
use crate::reason::Reason;

const BOOK_ROWS: usize = 6;

#[derive(Serialize)]
pub struct LevelView {
    pub px: Fx,
    pub qty: Fx,
}

#[derive(Serialize)]
pub struct OrderView {
    pub px: Fx,
    pub qty: Fx,
    /// False while the order is still on its way to the exchange.
    pub live: bool,
    /// Visible size queued in front of it under the strict rule: the farthest back it can be.
    pub ahead: Fx,
}

#[derive(Serialize)]
pub struct Snapshot {
    pub symbol: String,
    pub now_us: Ts,
    pub reason: Reason,
    pub sentence: &'static str,
    pub bids: Vec<LevelView>,
    pub asks: Vec<LevelView>,
    pub bid_order: Option<OrderView>,
    pub ask_order: Option<OrderView>,
    pub position: Fx,
    pub maker_fills: u32,
    pub unwind_fills: u32,
    /// Cash plus what the position would bring in if sold into the visible book now, after the fee.
    pub net_quote: String,
    pub feed_fresh: bool,
    pub leader_seen: bool,
}

fn order_view(slot: &super::Slot) -> Option<OrderView> {
    let view = |o: &Order, live| OrderView { px: o.px, qty: o.rem, live, ahead: o.ahead };
    match (&slot.cur, &slot.next) {
        (Some(cur), _) if cur.cancel_at.is_none() => Some(view(cur, true)),
        (_, Some(next)) => Some(view(next, false)),
        _ => None,
    }
}

fn rows(levels: Vec<crate::events::Level>) -> Vec<LevelView> {
    levels.into_iter().take(BOOK_ROWS).map(|l| LevelView { px: l.px, qty: l.qty }).collect()
}

impl Engine {
    /// The state of the first selected pair.
    pub fn snapshot(&self) -> Option<Snapshot> {
        let pair = self.pairs.iter().flatten().next()?;
        Some(Snapshot {
            symbol: self.instruments.list[pair.index].symbol.clone(),
            now_us: self.now,
            reason: pair.reason,
            sentence: pair.reason.sentence(),
            bids: rows(pair.book.levels(Side::Buy)),
            asks: rows(pair.book.levels(Side::Sell)),
            bid_order: order_view(&pair.slots[0]),
            ask_order: order_view(&pair.slots[1]),
            position: pair.position,
            maker_fills: pair.maker_fills,
            unwind_fills: pair.unwind_fills,
            net_quote: decimal(pair.cash + pair.closing_value(), 16),
            feed_fresh: pair.fresh,
            leader_seen: pair.leader.is_some(),
        })
    }

    /// Fill rows from `from` on. A row's markouts are filled in as time passes, so the page asks again.
    pub fn fills_from(&self, from: usize) -> &[crate::result::FillRow] {
        &self.fills[from.min(self.fills.len())..]
    }
}
