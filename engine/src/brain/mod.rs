//! The brain: the regime signals (change points, a hidden Markov model, one-sided trade flow) on one decision
//! clock, and the strategy that stays out of the market when they say the market is dangerous.

pub mod bocpd;
pub mod hmm;
pub mod regime;
pub mod sampler;
pub mod study;

use std::sync::OnceLock;

use crate::events::{Side, Ts};
use crate::fixed::Fx;
use crate::reason::Reason;
use crate::strategy::{Decision, Plain, Strategy, View};
use regime::{Params, Regime};
use sampler::{Sampler, Second};

const EMBEDDED: &str = include_str!("../../data/brain-params.json");

/// The parameters saved with the engine.
pub fn embedded_params() -> &'static Params {
    static PARAMS: OnceLock<Params> = OnceLock::new();
    PARAMS.get_or_init(|| serde_json::from_str(EMBEDDED).expect("brain-params.json is valid"))
}

/// Plain, gated by the regime signals.
pub struct Brain {
    params: &'static Params,
    sampler: Sampler,
    regime: Option<Regime>,
    finished: Vec<Second>,
    unsafe_now: bool,
    warm: bool,
}

impl Brain {
    pub fn new(params: &'static Params) -> Brain {
        Brain { params, sampler: Sampler::new(), regime: None, finished: Vec::new(), unsafe_now: false, warm: false }
    }

    fn absorb(&mut self, symbol: &str) {
        let params = self.params;
        let regime =
            self.regime.get_or_insert_with(|| Regime::new(params.hmm.clone(), params.scale_of(symbol)));
        for second in self.finished.drain(..) {
            let signals = regime.step(&second);
            self.warm = signals.warm;
            self.unsafe_now = signals.unsafe_to_quote(params.gate);
        }
    }
}

impl Strategy for Brain {
    fn on_trade(&mut self, ts: Ts, px: Fx, qty: Fx, buyer_is_maker: bool) {
        self.sampler.trade(ts, px.to_f64() * qty.to_f64(), buyer_is_maker, &mut self.finished);
    }

    fn decide(&mut self, view: &View) -> Decision {
        if let (Some(bid), Some(ask), Some(mid)) =
            (view.book.best(Side::Buy), view.book.best(Side::Sell), view.book.mid())
        {
            let mid = mid.to_f64();
            self.sampler.book(view.now, mid, (ask.px.to_f64() - bid.px.to_f64()) / mid * 1e4, &mut self.finished);
        }
        self.absorb(&view.instrument.symbol);
        if view.unwinding || !view.feed_fresh || view.book.best(Side::Buy).is_none() {
            return Plain.decide(view);
        }
        if !self.warm {
            return Decision::none(Reason::WarmingUp);
        }
        if self.unsafe_now {
            return Decision::none(Reason::RegimeUnsafe);
        }
        Plain.decide(view)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::book::Book;
    use crate::config::Config;
    use crate::events::{Level, SECOND};
    use crate::instrument::Instruments;
    use regime::Gate;

    fn params(gate: Gate) -> &'static Params {
        let mut params = embedded_params().clone();
        params.gate = gate;
        Box::leak(Box::new(params))
    }

    fn book(bid: &str, ask: &str) -> Book {
        let level = |px: &str| Level { px: Fx::parse(px).unwrap(), qty: Fx::parse("1000").unwrap() };
        let mut book = Book::default();
        book.apply_depth(0, vec![level(bid)], vec![level(ask)]);
        book
    }

    fn decide_at(brain: &mut Brain, now: Ts, book: &Book) -> Reason {
        let instruments = Instruments::embedded();
        let config = Config::default();
        let view = View {
            now,
            instrument: &instruments.list[instruments.pair_by_symbol("USDCUSD").unwrap()],
            book,
            leader: None,
            position: Fx::ZERO,
            bid_quote: None,
            ask_quote: None,
            feed_fresh: true,
            unwinding: false,
            config: &config,
        };
        brain.decide(&view).reason
    }

    #[test]
    fn it_warms_up_then_quotes_then_stays_out_after_a_jump() {
        let mut brain = Brain::new(params(Gate { change_point: true, ..Gate::default() }));
        let calm = book("1.0000", "1.0001");
        assert_eq!(decide_at(&mut brain, SECOND / 2, &calm), Reason::WarmingUp);
        for s in 1..=90 {
            decide_at(&mut brain, s * SECOND + 1, &calm);
        }
        assert_eq!(decide_at(&mut brain, 91 * SECOND, &calm), Reason::QuotingBothSides);
        let jumped = book("1.0100", "1.0101");
        decide_at(&mut brain, 91 * SECOND + 500_000, &jumped);
        assert_eq!(decide_at(&mut brain, 92 * SECOND + 1, &jumped), Reason::RegimeUnsafe);
        for s in 93..=110 {
            decide_at(&mut brain, s * SECOND + 1, &jumped);
        }
        assert_eq!(decide_at(&mut brain, 111 * SECOND, &jumped), Reason::QuotingBothSides);
    }

    #[test]
    fn a_gate_with_nothing_switched_on_never_stays_out() {
        let mut brain = Brain::new(params(Gate::default()));
        let calm = book("1.0000", "1.0001");
        let jumped = book("1.0100", "1.0101");
        for s in 1..=90 {
            decide_at(&mut brain, s * SECOND + 1, &calm);
        }
        decide_at(&mut brain, 91 * SECOND, &jumped);
        assert_eq!(decide_at(&mut brain, 92 * SECOND + 1, &jumped), Reason::QuotingBothSides);
    }
}
