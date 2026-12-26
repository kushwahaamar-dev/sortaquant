//! The two controls, calm and coin, against a flat book made by hand and against the plain strategy.

mod common;

use common::*;
use engine::reason::Reason;
use engine::testtape::generate;
use engine::{replay, tape::owned, SessionResult, Venue};

fn flat_then_jump(jump_ms: i64, end_ms: i64) -> Vec<String> {
    let mut lines = vec![gap(0, "connected")];
    let mut ms = 10;
    while ms <= end_ms {
        let (bid, ask) = if ms < jump_ms { ("100.00", "100.01") } else { ("100.06", "100.07") };
        lines.push(depth(ms, &format!(r#"[["{bid}","1.0"]]"#), &format!(r#"[["{ask}","1.0"]]"#)));
        ms += 100;
    }
    lines
}

#[test]
fn calm_waits_for_a_whole_window_then_quotes_and_goes_quiet_on_a_jump() {
    let mut config = common::config("strict");
    config.strategy = engine::config::StrategyKind::Calm;
    // The mid is 100.005 and then 100.065, a move of 6 basis points, over the 2 allowed.
    let result = run(config, &flat_then_jump(15_010, 16_000));
    let minute = &result.minutes[0];
    // It had a full window of flat prices at 9.91 s, so the orders are live from 10.01 s. The jump arrives
    // at 15.01 s and the orders are gone one latency later, at 15.11 s.
    assert_eq!((minute.bid_quote_us, minute.ask_quote_us), (5_100_000, 5_100_000));
    assert_eq!(minute.reason, Reason::VolatilityHigh);
}

#[test]
fn calm_says_it_is_warming_up_before_it_has_a_window() {
    let mut config = common::config("strict");
    config.strategy = engine::config::StrategyKind::Calm;
    let result = run(config, &flat_then_jump(100_000, 5_000));
    assert_eq!(result.minutes[0].bid_quote_us, 0);
    assert_eq!(result.minutes[0].reason, Reason::WarmingUp);
}

#[test]
fn calm_does_not_start_over_when_its_pair_goes_quiet() {
    let mut config = common::config("strict");
    config.strategy = engine::config::StrategyKind::Calm;
    let mut lines = flat_then_jump(1_000_000, 12_000);
    // The pair sends nothing from 12 s to 30 s while another pair keeps the feed alive, then repeats its book.
    lines.extend((25..=60).map(|n| bbo(n * 500, "ethusd", "10.00", "10.01")));
    lines.push(depth(30_000, r#"[["100.00","1.0"]]"#, r#"[["100.01","1.0"]]"#));
    lines.extend((61..=70).map(|n| bbo(n * 500, "ethusd", "10.00", "10.01")));
    let minute = &run(config, &lines).minutes[0];
    // Orders are live from 10.01 s to the end at 35 s, less the cancel latency's worth at the very end.
    assert!(minute.bid_quote_us >= 24_000_000, "{} us with a bid out", minute.bid_quote_us);
}

fn quoting_share(share: f64, symbols: &[&str]) -> (f64, SessionResult) {
    let tape = generate(symbols, 3000, 4);
    // The generated tape moves the touch far more often than a real one, so the order limits are lifted.
    let config = format!(
        r#"{{"strategy": "coin", "coin_share": {share}, "seed": 11, "orders_per_10s": 1000000, "orders_per_day": 1000000}}"#
    );
    let json = replay(&config, "t", vec![(Venue::Us, owned(tape.us)), (Venue::Com, owned(tape.com))]).unwrap();
    let result: SessionResult = serde_json::from_str(&json).unwrap();
    let span = (result.end_us - result.start_us) as f64;
    let quoted: i64 = result.minutes.iter().map(|m| m.bid_quote_us).sum();
    (quoted as f64 / (span * symbols.len() as f64), result)
}

#[test]
fn coin_quotes_for_about_the_share_it_was_given_and_is_never_quoting_at_zero() {
    let symbols = ["BTCUSD", "ETHUSDT", "SOLUSD", "XRPUSD", "ADAUSD", "DOGEUSD", "LTCUSD", "LINKUSD"];
    let symbols: Vec<&str> = symbols
        .into_iter()
        .filter(|s| engine::instrument::Instruments::embedded().pair_by_symbol(s).is_some())
        .collect();
    assert!(symbols.len() >= 6);
    let (share, result) = quoting_share(0.3, &symbols);
    // 30 s of tape per pair is three blocks, so this is loose: it only shows the share is not 0 or 1.
    assert!((0.1..0.6).contains(&share), "quoted {share}");
    assert!(result.minutes.iter().any(|m| m.reason == Reason::RandomPause));
    assert_eq!(quoting_share(0.0, &symbols).0, 0.0);
}

#[test]
fn coin_at_one_is_the_plain_strategy() {
    let tape = generate(&["BTCUSD", "ETHUSDT"], 1500, 6);
    let run_with = |strategy: &str| {
        let config = format!(r#"{{"strategy": "{strategy}", "coin_share": 1.0}}"#);
        let json =
            replay(&config, "t", vec![(Venue::Us, owned(tape.us.clone())), (Venue::Com, owned(tape.com.clone()))])
                .unwrap();
        serde_json::from_str::<SessionResult>(&json).unwrap()
    };
    let (plain, coin) = (run_with("plain"), run_with("coin"));
    assert!(plain.fills.len() > 10);
    assert_eq!(serde_json::to_string(&plain.fills).unwrap(), serde_json::to_string(&coin.fills).unwrap());
}
