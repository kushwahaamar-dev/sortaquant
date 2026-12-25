//! Lines in the recorder's format, built by hand, and a strategy that never changes its mind.

#![allow(dead_code)]

use engine::events::Side;
use engine::fixed::Fx;
use engine::reason::Reason;
use engine::result::{FillKind, SessionResult};
use engine::strategy::{Decision, Quote, Strategy, View};
use engine::{Config, Engine, Venue};

pub const T0_NS: i64 = 1_800_000_000_000_000_000;

pub fn ns(ms: i64) -> i64 {
    T0_NS + ms * 1_000_000
}

pub fn gap(ms: i64, reason: &str) -> String {
    format!(r#"{{"r": {}, "gap": "{reason}"}}"#, ns(ms))
}

pub fn depth(ms: i64, bids: &str, asks: &str) -> String {
    format!(
        r#"{{"r":{},"m":{{"stream":"btcusd@depth20@100ms","data":{{"lastUpdateId":1,"bids":{bids},"asks":{asks}}}}}}}"#,
        ns(ms)
    )
}

pub fn bbo(ms: i64, stream_symbol: &str, bid: &str, ask: &str) -> String {
    format!(
        r#"{{"r":{},"m":{{"stream":"{stream_symbol}@bookTicker","data":{{"u":1,"s":"X","b":"{bid}","B":"1","a":"{ask}","A":"1"}}}}}}"#,
        ns(ms)
    )
}

/// A trade on BTCUSD. `sell_hits_bid` is the exchange's "buyer is maker" flag.
pub fn trade(ms: i64, id: u64, px: &str, qty: &str, sell_hits_bid: bool) -> String {
    format!(
        r#"{{"r":{},"m":{{"stream":"btcusd@trade","data":{{"t":{id},"p":"{px}","q":"{qty}","m":{sell_hits_bid}}}}}}}"#,
        ns(ms)
    )
}

pub const BIDS: &str = r#"[["100.00","1.0"],["99.99","2.0"]]"#;
pub const ASKS: &str = r#"[["100.01","1.0"],["100.02","2.0"]]"#;

/// The first lines of every hand-made tape: the feed connects at 0 ms and a book arrives at 10 ms. The robot's
/// first orders therefore go live at 110 ms, 100 ms of latency later.
pub fn open_book() -> Vec<String> {
    vec![gap(0, "connected"), depth(10, BIDS, ASKS)]
}

pub fn config(queue_rule: &str) -> Config {
    Config::from_json(&format!(r#"{{"pairs": ["BTCUSD"], "queue_rule": "{queue_rule}"}}"#)).unwrap()
}

pub fn run(config: Config, lines: &[String]) -> SessionResult {
    let mut engine = Engine::new(config, "test").unwrap();
    for line in lines {
        engine.feed_line(Venue::Us, line).unwrap();
    }
    engine.finish()
}

pub fn run_with(config: Config, strategy: Fixed, lines: &[String]) -> SessionResult {
    let count = engine::instrument::Instruments::embedded().list.len();
    let strategies: Vec<Box<dyn Strategy>> = (0..count).map(|_| Box::new(strategy) as Box<dyn Strategy>).collect();
    let mut engine = Engine::with_strategies(config, "test", strategies).unwrap();
    for line in lines {
        engine.feed_line(Venue::Us, line).unwrap();
    }
    engine.finish()
}

pub const RULES: [&str; 3] = ["touch", "pro_rata", "strict"];

/// Maker fills as (price, quantity) text.
pub fn maker_fills(result: &SessionResult) -> Vec<(String, String)> {
    result
        .fills
        .iter()
        .filter(|f| f.kind == FillKind::Maker)
        .map(|f| (f.price.to_string(), f.qty.to_string()))
        .collect()
}

/// Always asks for the same bid and ask, as soon as the feed is up. Its orders do not depend on its fills, so
/// runs that differ only in the queue rule are comparable order by order.
#[derive(Clone, Copy)]
pub struct Fixed {
    pub bid: Option<Quote>,
    pub ask: Option<Quote>,
}

impl Strategy for Fixed {
    fn decide(&mut self, view: &View) -> Decision {
        if !view.feed_fresh {
            return Decision::none(Reason::FeedStale);
        }
        Decision { bid: self.bid, ask: self.ask, reason: Reason::QuotingBothSides }
    }
}

pub fn quote(px: &str, qty: &str) -> Option<Quote> {
    Some(Quote { px: Fx::parse(px).unwrap(), qty: Fx::parse(qty).unwrap() })
}

/// A configuration in which the cap can never be reached, so nothing is ever unwound.
pub fn uncapped(queue_rule: &str) -> Config {
    Config::from_json(&format!(
        r#"{{"pairs": ["BTCUSD"], "queue_rule": "{queue_rule}", "order_quote": "1", "cap_quote": "90000000000"}}"#
    ))
    .unwrap()
}

pub fn sign(side: Side) -> i64 {
    side.sign()
}

pub struct Rng(pub u64);

impl Rng {
    pub fn next(&mut self) -> u64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        self.0
    }

    pub fn below(&mut self, n: u64) -> u64 {
        self.next() % n
    }
}

/// A book that mostly sits at 100.00 / 100.01, with the size at the best bid growing and shrinking, now and then
/// shifted down a tick, and trades at, through and away from our prices.
pub fn random_tape(seed: u64, steps: i64) -> Vec<String> {
    let mut rng = Rng(seed * 2_654_435_761 + 1);
    let mut lines = open_book();
    let mut size = 10i64;
    let mut id = 0;
    for step in 1..steps {
        let ms = 10 + step * 50;
        size = (size + rng.below(9) as i64 - 4).clamp(0, 40);
        let shifted = rng.below(8) == 0;
        let (bid, ask) = if shifted { ("99.99", "100.00") } else { ("100.00", "100.01") };
        let bids = format!(r#"[["{bid}","{}.{}"],["99.98","3.0"]]"#, size / 10, size % 10);
        let asks = format!(r#"[["{ask}","1.0"],["100.02","2.0"]]"#);
        lines.push(depth(ms, &bids, &asks));
        if rng.below(10) < 4 {
            id += 1;
            let qty = format!("0.{}", 1 + rng.below(9));
            let line = match rng.below(6) {
                0 => trade(ms + 20, id, "99.99", &qty, true),
                1 => trade(ms + 20, id, "100.02", &qty, false),
                2 | 3 => trade(ms + 20, id, "100.01", &qty, false),
                _ => trade(ms + 20, id, "100.00", &qty, true),
            };
            lines.push(line);
        }
    }
    lines
}
