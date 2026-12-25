//! The visible book of one pair: the latest depth frame, with the best bid and
//! offer laid over it when that message is newer.

use crate::events::{Level, Side, Ts};
use crate::fixed::Fx;

#[derive(Clone, Debug, Default)]
pub struct Book {
    bids: Vec<Level>,
    asks: Vec<Level>,
    depth_ts: Ts,
    bbo: Option<(Ts, Level, Level)>,
}

impl Book {
    pub fn apply_depth(&mut self, ts: Ts, bids: Vec<Level>, asks: Vec<Level>) {
        self.bids = bids;
        self.asks = asks;
        self.depth_ts = ts;
    }

    pub fn apply_bbo(&mut self, ts: Ts, bid: Level, ask: Level) {
        self.bbo = Some((ts, bid, ask));
    }

    pub fn forget(&mut self) {
        *self = Book::default();
    }

    fn fresh_bbo(&self) -> Option<&(Ts, Level, Level)> {
        self.bbo.as_ref().filter(|(ts, ..)| *ts >= self.depth_ts)
    }

    /// Levels on one side, best first. `side` is the side of the order that would sit there.
    pub fn levels(&self, side: Side) -> Vec<Level> {
        let (depth, buy) = match side {
            Side::Buy => (&self.bids, true),
            Side::Sell => (&self.asks, false),
        };
        let Some((_, bid, ask)) = self.fresh_bbo() else { return depth.clone() };
        let top = if buy { *bid } else { *ask };
        let behind = |level: &&Level| if buy { level.px < top.px } else { level.px > top.px };
        std::iter::once(top).chain(depth.iter().filter(behind).copied()).collect()
    }

    pub fn best(&self, side: Side) -> Option<Level> {
        match (self.fresh_bbo(), side) {
            (Some((_, bid, _)), Side::Buy) => Some(*bid),
            (Some((_, _, ask)), Side::Sell) => Some(*ask),
            (None, Side::Buy) => self.bids.first().copied(),
            (None, Side::Sell) => self.asks.first().copied(),
        }
    }

    pub fn mid(&self) -> Option<Fx> {
        let bid = self.best(Side::Buy)?;
        let ask = self.best(Side::Sell)?;
        Some(Fx((bid.px.0 + ask.px.0) / 2))
    }

    /// The visible size at a price: `None` when the price lies outside the part of the book we can see.
    pub fn qty_at(&self, side: Side, px: Fx) -> Option<Fx> {
        let levels = self.levels(side);
        if let Some(level) = levels.iter().find(|l| l.px == px) {
            return Some(level.qty);
        }
        let worst = levels.last()?.px;
        let inside = match side {
            Side::Buy => px > worst,
            Side::Sell => px < worst,
        };
        inside.then_some(Fx::ZERO)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn lv(px: &str, qty: &str) -> Level {
        Level { px: Fx::parse(px).unwrap(), qty: Fx::parse(qty).unwrap() }
    }

    #[test]
    fn newer_bbo_replaces_the_top_of_a_depth_frame() {
        let mut book = Book::default();
        book.apply_depth(10, vec![lv("100", "1"), lv("99", "2")], vec![lv("101", "1"), lv("102", "2")]);
        assert_eq!(book.best(Side::Buy), Some(lv("100", "1")));
        book.apply_bbo(11, lv("99.5", "3"), lv("101", "4"));
        assert_eq!(book.best(Side::Buy), Some(lv("99.5", "3")));
        assert_eq!(book.levels(Side::Buy), vec![lv("99.5", "3"), lv("99", "2")]);
        assert_eq!(book.levels(Side::Sell), vec![lv("101", "4"), lv("102", "2")]);
        assert_eq!(book.mid(), Some(Fx::parse("100.25").unwrap()));
        book.apply_depth(12, vec![lv("100", "5")], vec![lv("101", "5")]);
        assert_eq!(book.best(Side::Buy), Some(lv("100", "5")));
    }

    #[test]
    fn size_is_unknown_beyond_the_visible_levels() {
        let mut book = Book::default();
        book.apply_depth(10, vec![lv("100", "1"), lv("99", "2")], vec![lv("101", "1")]);
        assert_eq!(book.qty_at(Side::Buy, Fx::parse("99").unwrap()), Some(Fx::parse("2").unwrap()));
        assert_eq!(book.qty_at(Side::Buy, Fx::parse("99.5").unwrap()), Some(Fx::ZERO));
        assert_eq!(book.qty_at(Side::Buy, Fx::parse("90").unwrap()), None);
    }
}
