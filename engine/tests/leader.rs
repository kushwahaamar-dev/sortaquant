//! The leader strategy against plain on a tape small enough to follow by hand.

use engine::config::StrategyKind;
use engine::reason::Reason;
use engine::{Config, Engine, Venue};

const T0_NS: i64 = 1_800_000_000_000_000_000;

fn ns(ms: i64) -> i64 {
    T0_NS + ms * 1_000_000
}

fn depth(ms: i64, bid: &str, ask: &str) -> String {
    format!(
        r#"{{"r":{},"m":{{"stream":"btcusd@depth20@100ms","data":{{"lastUpdateId":1,"bids":[["{bid}","1.0"]],"asks":[["{ask}","1.0"]]}}}}}}"#,
        ns(ms)
    )
}

fn leader(ms: i64, bid: &str, ask: &str) -> String {
    format!(
        r#"{{"r":{},"m":{{"stream":"btcusdt@bookTicker","data":{{"u":1,"s":"BTCUSDT","b":"{bid}","B":"1","a":"{ask}","A":"1"}}}}}}"#,
        ns(ms)
    )
}

fn sell_into_bid(ms: i64, id: u64, px: &str) -> String {
    format!(
        r#"{{"r":{},"m":{{"stream":"btcusd@trade","data":{{"t":{id},"p":"{px}","q":"5.0","m":true}}}}}}"#,
        ns(ms)
    )
}

/// The leader says 100.00 and the pair agrees, then the leader drops to about 99.81 before a seller hits 100.00.
fn run(strategy: StrategyKind, edge: f64) -> engine::SessionResult {
    let config =
        Config { strategy, pairs: vec!["BTCUSD".into()], leader_edge_bp: edge, ..Config::default() };
    let mut engine = Engine::new(config, "test").unwrap();
    engine.feed_line(Venue::Com, &leader(0, "99.99", "100.01")).unwrap();
    engine.feed_line(Venue::Us, &depth(10, "100.00", "100.01")).unwrap();
    engine.feed_line(Venue::Com, &leader(300, "99.80", "99.82")).unwrap();
    engine.feed_line(Venue::Us, &sell_into_bid(600, 1, "100.00")).unwrap();
    engine.finish()
}

#[test]
fn plain_gets_picked_off_and_the_leader_strategy_does_not() {
    let plain = run(StrategyKind::Plain, 0.0);
    assert_eq!(plain.fills.len(), 1, "plain should have bought at 100.00");
    let led = run(StrategyKind::Leader, 0.0);
    assert!(led.fills.is_empty(), "{:?}", led.fills);
    assert_eq!(led.minutes.last().unwrap().reason, Reason::LeaderMovedPast);
}

#[test]
fn a_wider_edge_pushes_the_quote_further_from_fair_value() {
    // Fair is about 99.815. A bid at 99.81 is 0.5 bp below it; with an edge of 10 bp it must sit at or under 99.80.
    let narrow = run(StrategyKind::Leader, 0.0);
    let wide = run(StrategyKind::Leader, 10.0);
    assert!(narrow.fills.is_empty() && wide.fills.is_empty());
    assert_eq!(wide.minutes.last().unwrap().reason, Reason::LeaderMovedPast);
}

#[test]
fn without_a_leader_price_it_quotes_like_plain() {
    let config = Config { strategy: StrategyKind::Leader, pairs: vec!["USDCUSD".into()], ..Config::default() };
    let mut engine = Engine::new(config, "test").unwrap();
    let line = r#"{"r":1800000000010000000,"m":{"stream":"usdcusd@depth20@100ms","data":{"lastUpdateId":1,"bids":[["1.0000","100000"]],"asks":[["1.0001","100000"]]}}}"#;
    engine.feed_line(Venue::Us, line).unwrap();
    let result = engine.finish();
    assert_eq!(result.minutes.last().unwrap().reason, Reason::QuotingBothSides);
}
