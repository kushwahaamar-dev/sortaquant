//! The strategy contract. A strategy sees the `View`, answers with a `Decision`, and nothing else.
//! It cannot place an order itself, read the queue, or see its own fills except through `position`.

use crate::book::Book;
use crate::brain::Brain;
use crate::config::{Config, StrategyKind};
use crate::controls::{Calm, Coin};
use crate::error::Result;
use crate::events::{Side, Ts};
use crate::fixed::{Fx, SCALE};
use crate::instrument::Instrument;
use crate::reason::Reason;

/// The leading price of this pair's counterpart on Binance.com.
#[derive(Clone, Copy, Debug)]
pub struct LeaderPrice {
    pub bid: Fx,
    pub ask: Fx,
    pub ts: Ts,
}

pub struct View<'a> {
    pub now: Ts,
    pub instrument: &'a Instrument,
    pub book: &'a Book,
    pub leader: Option<LeaderPrice>,
    /// Base currency held, negative when owed. Starts at zero.
    pub position: Fx,
    /// The price of the order it has out (or has asked for) on each side.
    pub bid_quote: Option<Fx>,
    pub ask_quote: Option<Fx>,
    /// False when the depth feed has gone quiet or the connection dropped.
    pub feed_fresh: bool,
    /// True while a taker order to flatten the position is on its way.
    pub unwinding: bool,
    pub config: &'a Config,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Quote {
    pub px: Fx,
    pub qty: Fx,
}

/// What the strategy wants resting after this event. `None` means no order on that side.
/// An order already resting at the asked price keeps its place in the queue.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Decision {
    pub bid: Option<Quote>,
    pub ask: Option<Quote>,
    pub reason: Reason,
}

impl Decision {
    pub fn none(reason: Reason) -> Decision {
        Decision { bid: None, ask: None, reason }
    }
}

pub trait Strategy {
    fn decide(&mut self, view: &View) -> Decision;

    /// Told about every trade of its pair before `decide` is called for it. Most strategies ignore trades.
    fn on_trade(&mut self, _ts: Ts, _px: Fx, _qty: Fx, _buyer_is_maker: bool) {}
}

/// The strategy for one pair. `pair` is the index in the instrument list.
pub fn build(config: &Config, pair: usize) -> Result<Box<dyn Strategy>> {
    match config.strategy {
        StrategyKind::Plain => Ok(Box::new(Plain)),
        StrategyKind::Calm => Ok(Box::new(Calm::new(config))),
        StrategyKind::Coin => Ok(Box::new(Coin::new(config, pair))),
        StrategyKind::Leader => Ok(Box::new(crate::leader::Leader::default())),
        StrategyKind::Brain => Ok(Box::new(Brain::new(crate::brain::embedded_params()))),
    }
}

/// The size of one order at a price: the configured amount rounded down to a lot, or `None` if the pair's minimums rule it out.
pub fn order_qty(view: &View, px: Fx) -> Option<Fx> {
    let raw = i128::from(view.config.order_quote.0) * i128::from(SCALE) / i128::from(px.0);
    let qty = Fx(i64::try_from(raw).ok()?).round_down_to(view.instrument.lot);
    let big_enough = qty >= view.instrument.min_qty && qty.times(px) >= view.instrument.min_notional.times(Fx(SCALE));
    big_enough.then_some(qty)
}

/// Joins the best price on both sides with a fixed size, and stops adding to a side that is full.
pub struct Plain;

impl Strategy for Plain {
    fn decide(&mut self, view: &View) -> Decision {
        plain(view)
    }
}

/// What `Plain` does. The controls start from it and only ever take quotes away.
pub fn plain(view: &View) -> Decision {
    if view.unwinding {
        return Decision::none(Reason::Unwinding);
    }
    if !view.feed_fresh {
        return Decision::none(Reason::FeedStale);
    }
    let (Some(bid), Some(ask)) = (view.book.best(Side::Buy), view.book.best(Side::Sell)) else {
        return Decision::none(Reason::WaitingForBook);
    };
    let (Some(buy_qty), Some(sell_qty)) = (order_qty(view, bid.px), order_qty(view, ask.px)) else {
        return Decision::none(Reason::OrderTooSmall);
    };
    let cap = view.config.cap_quote.times(Fx(SCALE));
    let can_buy = (view.position + buy_qty).times(bid.px) <= cap;
    let can_sell = (-view.position + sell_qty).times(ask.px) <= cap;
    Decision {
        bid: can_buy.then_some(Quote { px: bid.px, qty: buy_qty }),
        ask: can_sell.then_some(Quote { px: ask.px, qty: sell_qty }),
        reason: match (can_buy, can_sell) {
            (true, true) => Reason::QuotingBothSides,
            (false, _) => Reason::NotBuyingInventoryFull,
            (true, false) => Reason::NotSellingInventoryFull,
        },
    }
}

impl Decision {
    pub fn quotes(&self) -> bool {
        self.bid.is_some() || self.ask.is_some()
    }
}
