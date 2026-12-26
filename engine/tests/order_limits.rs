//! The account's order limits: a robot that re-quotes on every change of the touch cannot send more than the
//! exchange lets an account send, and it recovers once the window has passed.

mod common;

use common::*;
use engine::Config;

/// The best bid steps between two prices every 50 ms for `steps` steps, so plain wants a new bid each time.
fn flickering_book(steps: i64) -> Vec<String> {
    let mut lines = open_book();
    for step in 1..=steps {
        let bid = if step % 2 == 0 { "100.00" } else { "99.99" };
        lines.push(bbo(10 + step * 50, "btcusd", bid, "100.02"));
    }
    lines
}

fn sent(result: &engine::SessionResult) -> u32 {
    result.minutes.iter().map(|m| m.orders_sent).sum()
}

#[test]
fn no_more_orders_go_out_than_the_limit_in_any_ten_seconds() {
    let config = Config::from_json(r#"{"pairs": ["BTCUSD"], "orders_per_10s": 10}"#).unwrap();
    // 100 steps of 50 ms is 5 seconds.
    assert_eq!(sent(&run(config, &flickering_book(100))), 10);
}

#[test]
fn without_the_limit_the_same_tape_sends_an_order_for_nearly_every_step() {
    let config = Config::from_json(r#"{"pairs": ["BTCUSD"]}"#).unwrap();
    let orders = sent(&run(config, &flickering_book(100)));
    assert!(orders > 90, "{orders}");
}

#[test]
fn ordering_resumes_when_the_window_has_passed() {
    let config = Config::from_json(r#"{"pairs": ["BTCUSD"], "orders_per_10s": 10}"#).unwrap();
    let mut lines = flickering_book(100);
    // Keep the feed alive for 12 seconds, then move the touch again.
    lines.extend((1..=12).map(|s| bbo(5_010 + s * 1_000, "btcusd", "100.00", "100.02")));
    lines.push(bbo(18_100, "btcusd", "99.99", "100.02"));
    lines.push(bbo(18_200, "btcusd", "100.00", "100.02"));
    let orders = sent(&run(config, &lines));
    assert!(orders > 10, "{orders}");
}

#[test]
fn the_daily_limit_holds_too() {
    let config = Config::from_json(r#"{"pairs": ["BTCUSD"], "orders_per_day": 5}"#).unwrap();
    assert_eq!(sent(&run(config, &flickering_book(100))), 5);
}

#[test]
fn a_limit_of_zero_is_refused() {
    assert!(Config::from_json(r#"{"orders_per_10s": 0}"#).is_err());
    assert!(Config::from_json(r#"{"orders_per_day": 0}"#).is_err());
}
