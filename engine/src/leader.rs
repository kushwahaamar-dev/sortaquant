//! Plain, but the quotes follow the leading price on Binance.com. Fair value is the leader's mid plus a slowly learnt
//! offset (the usual gap between the two venues, which is about 4 basis points for dollar pairs because the leader
//! quotes in USDT). A quote that would sit on the wrong side of fair value, by more than the configured edge, is
//! moved down (bids) or up (asks) to the nearest price on the right side.

use crate::events::{Side, Ts, SECOND};
use crate::fixed::{Fx, SCALE};
use crate::reason::Reason;
use crate::strategy::{order_qty, Decision, Plain, Quote, Strategy, View};

/// The offset is a running average with this time constant.
const OFFSET_TIME_CONSTANT: Ts = 60 * SECOND;
/// A leader price older than this is not used.
const LEADER_MAX_AGE: Ts = SECOND;

#[derive(Default)]
pub struct Leader {
    /// How far the pair's mid sits above the leader's, as a fraction.
    offset: Option<f64>,
    updated: Ts,
}

impl Leader {
    fn learn(&mut self, now: Ts, own_mid: f64, leader_mid: f64) -> f64 {
        let seen = own_mid / leader_mid - 1.0;
        let offset = match self.offset {
            None => seen,
            Some(old) => {
                let dt = (now - self.updated).max(0) as f64;
                old + (seen - old) * dt / (OFFSET_TIME_CONSTANT as f64 + dt)
            }
        };
        self.offset = Some(offset);
        self.updated = now;
        offset
    }
}

/// The largest multiple of `tick` that does not exceed `price`.
fn floor_to(price: f64, tick: Fx) -> Fx {
    Fx((price * SCALE as f64).floor() as i64).round_down_to(tick)
}

/// The smallest multiple of `tick` that is not below `price`.
fn ceil_to(price: f64, tick: Fx) -> Fx {
    let down = floor_to(price, tick);
    if (down.0 as f64) < (price * SCALE as f64).ceil() {
        Fx(down.0 + tick.0)
    } else {
        down
    }
}

impl Strategy for Leader {
    fn decide(&mut self, view: &View) -> Decision {
        let plain = Plain.decide(view);
        let (Some(leader), Some(own_mid)) = (view.leader, view.book.mid()) else { return plain };
        if view.now - leader.ts > LEADER_MAX_AGE {
            return plain;
        }
        let leader_mid = (leader.bid.to_f64() + leader.ask.to_f64()) / 2.0;
        let offset = self.learn(view.now, own_mid.to_f64(), leader_mid);
        let fair = leader_mid * (1.0 + offset);
        let edge = view.config.leader_edge_bp * 1e-4;
        let tick = view.instrument.tick;
        let mut moved = false;
        let mut shift = |quote: Option<Quote>, side: Side| {
            let quote = quote?;
            let safe = match side {
                Side::Buy => quote.px.min(floor_to(fair * (1.0 - edge), tick)),
                Side::Sell => quote.px.max(ceil_to(fair * (1.0 + edge), tick)),
            };
            if safe == quote.px {
                return Some(quote);
            }
            moved = true;
            order_qty(view, safe).map(|qty| Quote { px: safe, qty })
        };
        let bid = shift(plain.bid, Side::Buy);
        let ask = shift(plain.ask, Side::Sell);
        Decision { bid, ask, reason: if moved { Reason::LeaderMovedPast } else { plain.reason } }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rounding_goes_the_right_way() {
        let tick = Fx::parse("0.01").unwrap();
        assert_eq!(floor_to(100.019, tick), Fx::parse("100.01").unwrap());
        assert_eq!(ceil_to(100.011, tick), Fx::parse("100.02").unwrap());
        assert_eq!(ceil_to(100.01, tick), Fx::parse("100.01").unwrap());
        assert_eq!(floor_to(100.01, tick), Fx::parse("100.01").unwrap());
    }

    #[test]
    fn the_offset_moves_slowly_toward_what_it_sees() {
        let mut leader = Leader::default();
        assert!((leader.learn(0, 100.04, 100.0) - 0.0004).abs() < 1e-12);
        let after = leader.learn(SECOND, 100.0, 100.0);
        assert!(after > 0.0003 && after < 0.0004, "{after}");
    }
}
