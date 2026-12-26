//! A feed that drops while the robot holds inventory, and how fills are labelled.

mod common;

use common::*;
use engine::result::FillKind;

/// Two bids filled by trades through the price: the second one takes the position to the cap, which schedules the
/// unwind for 100 ms later, at 400 ms.
fn up_to_the_cap() -> Vec<String> {
    let mut lines = open_book();
    lines.push(trade(150, 1, "99.99", "1", true));
    lines.push(trade(300, 2, "99.99", "1", true));
    lines
}

fn unwinds(result: &engine::SessionResult) -> usize {
    result.fills.iter().filter(|f| f.kind == FillKind::Unwind).count()
}

#[test]
fn without_a_gap_the_position_at_the_cap_is_unwound() {
    let mut lines = up_to_the_cap();
    lines.push(depth(600, BIDS, ASKS));
    let result = run(config("strict"), &lines);
    assert_eq!(unwinds(&result), 1);
}

#[test]
fn a_gap_between_the_fill_and_the_unwind_does_not_leave_the_position_held() {
    let mut lines = up_to_the_cap();
    lines.push(gap(350, "closed"));
    lines.push(depth(360, BIDS, ASKS));
    lines.push(depth(700, BIDS, ASKS));
    let result = run(config("strict"), &lines);
    assert_eq!(unwinds(&result), 1);
    assert_eq!(result.pairs[0].position.to_string(), "0");
}

#[test]
fn a_session_that_ends_in_a_gap_values_what_it_holds_at_the_last_bid_less_the_taker_fee() {
    let mut lines = open_book();
    lines.push(trade(150, 1, "99.99", "1", true));
    lines.push(gap(400, "closed"));
    let result = run(config("strict"), &lines);
    let pair = &result.pairs[0];
    assert_eq!(pair.position.to_string(), "0.5");
    let closing: f64 = pair.closing_value_quote.parse().unwrap();
    assert!((closing - 0.5 * 100.00 * 0.9998).abs() < 1e-6, "{closing}");
}

#[test]
fn a_fill_is_marked_through_when_the_trade_printed_beyond_the_price() {
    let mut lines = open_book();
    lines.push(trade(150, 1, "99.99", "1", true));
    // The next bid is live from 250 ms with the whole 1.0 shown at 100.00 ahead of it; this trade is at its price.
    lines.push(trade(400, 2, "100.00", "1.2", true));
    let result = run(config("strict"), &lines);
    let makers: Vec<bool> = result.fills.iter().filter(|f| f.kind == FillKind::Maker).map(|f| f.through).collect();
    assert_eq!(makers, [true, false]);
}

#[test]
fn a_short_position_valued_after_a_gap_costs_the_ask_plus_the_taker_fee() {
    let mut lines = open_book();
    lines.push(trade(150, 1, "100.02", "1", false));
    lines.push(gap(400, "closed"));
    let result = run(config("strict"), &lines);
    let pair = &result.pairs[0];
    assert_eq!(pair.position.to_string(), "-0.49995");
    let closing: f64 = pair.closing_value_quote.parse().unwrap();
    assert!((closing + 0.49995 * 100.01 * 1.0002).abs() < 1e-6, "{closing}");
}
