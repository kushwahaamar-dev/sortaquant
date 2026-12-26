//! The three queue rules checked by hand on tapes small enough to follow, then against each other.
//! In every hand-made tape the book shows 1.0 at the best bid, and the robot's bid of 0.5 goes live at 110 ms.

mod common;

use common::*;
use engine::result::FillKind;

fn fills_under(rule: &str, extra: Vec<String>) -> Vec<(String, String)> {
    let mut lines = open_book();
    lines.extend(extra);
    maker_fills(&run(config(rule), &lines))
}

fn expect(rule: &str, extra: Vec<String>, want: &[(&str, &str)]) {
    let want: Vec<(String, String)> = want.iter().map(|(p, q)| (p.to_string(), q.to_string())).collect();
    assert_eq!(fills_under(rule, extra), want, "queue rule {rule}");
}

#[test]
fn a_book_that_filled_up_and_then_shrank_is_where_the_rules_part() {
    // 1.0 ahead at first. A frame at 200 ms shows 3.0, so 2.0 joined behind. A frame at 300 ms shows 1.5.
    // A trade of 0.8 at 100.00 at 450 ms, too late to be what the shrinking frame was showing.
    let tape = || {
        vec![
            depth(200, r#"[["100.00","3.0"]]"#, ASKS),
            depth(300, r#"[["100.00","1.5"]]"#, ASKS),
            trade(450, 1, "100.00", "0.8", true),
        ]
    };
    // Touch: nothing is ahead, so the whole 0.5 order fills.
    expect("touch", tape(), &[("100", "0.5")]);
    // Pro rata: the book lost half of 3.0, so half of the 1.0 ahead went too, leaving 0.5. The trade uses it up
    // and fills the other 0.3.
    expect("pro_rata", tape(), &[("100", "0.3")]);
    // Strict: 1.5 is still visible, so all 1.0 could still be ahead. 0.8 leaves 0.2 ahead and nothing fills.
    expect("strict", tape(), &[]);
}

#[test]
fn a_book_message_that_arrives_before_the_trade_it_shows_is_not_counted_twice() {
    // The book drops from 1.0 to 0.4 at 300 ms, and the trade of 0.6 that did it is written to the tape at 320 ms.
    // The order was behind all of the 1.0, so after the trade 0.4 is still ahead and nothing fills.
    let early_book = || vec![depth(300, r#"[["100.00","0.4"]]"#, ASKS), trade(320, 1, "100.00", "0.6", true)];
    expect("touch", early_book(), &[("100", "0.5")]);
    expect("pro_rata", early_book(), &[]);
    expect("strict", early_book(), &[]);
    // The same trade written before the book message gives the same answer.
    let late_book = || vec![trade(300, 1, "100.00", "0.6", true), depth(320, r#"[["100.00","0.4"]]"#, ASKS)];
    expect("pro_rata", late_book(), &[]);
    expect("strict", late_book(), &[]);
}

#[test]
fn a_trade_that_clears_the_level_fills_the_part_beyond_the_queue_even_when_the_book_comes_first() {
    // 1.5 trades at 100.00: the 1.0 ahead goes first and the last 0.5 fills the order. The book message showing
    // the level gone arrives first. Every order of arrival gives 0.5.
    let book_first = || vec![depth(300, r#"[["99.99","2.0"]]"#, ASKS), trade(320, 1, "100.00", "1.5", true)];
    let trade_first = || vec![trade(300, 1, "100.00", "1.5", true), depth(320, r#"[["99.99","2.0"]]"#, ASKS)];
    for rule in ["pro_rata", "strict"] {
        expect(rule, book_first(), &[("100", "0.5")]);
        expect(rule, trade_first(), &[("100", "0.5")]);
    }
}

#[test]
fn partial_fills_add_up_to_the_order_and_no_more() {
    let tape = || {
        vec![
            trade(400, 1, "100.00", "0.6", true),
            trade(440, 2, "100.00", "0.6", true),
            trade(480, 3, "100.00", "0.6", true),
        ]
    };
    // Touch fills the whole 0.5 on the first trade. The new order it then sends is not live before 500 ms.
    expect("touch", tape(), &[("100", "0.5")]);
    // 0.6 clears 0.6 of the 1.0 ahead. The next 0.6 clears the last 0.4 and fills 0.2. The third fills the
    // last 0.3 of the order, and the 0.3 left over from that trade goes unused.
    expect("pro_rata", tape(), &[("100", "0.2"), ("100", "0.3")]);
    expect("strict", tape(), &[("100", "0.2"), ("100", "0.3")]);
}

#[test]
fn a_trade_through_the_price_fills_at_the_orders_own_price_under_every_rule() {
    for rule in RULES {
        expect(rule, vec![trade(400, 1, "99.99", "0.3", true)], &[("100", "0.3")]);
    }
}

#[test]
fn nothing_fills_before_the_order_is_live() {
    for rule in RULES {
        expect(rule, vec![trade(60, 1, "99.99", "5", true), trade(109, 2, "100.00", "5", true)], &[]);
    }
}

#[test]
fn a_through_trade_clears_the_queue_for_the_trades_after_it() {
    // The through trade means everything ahead has traded. A later trade at the price then fills at once.
    let tape = || vec![trade(400, 1, "99.99", "0.1", true), trade(420, 2, "100.00", "0.2", true)];
    for rule in RULES {
        expect(rule, tape(), &[("100", "0.1"), ("100", "0.2")]);
    }
}

#[test]
fn the_sell_side_follows_the_same_rules_mirrored() {
    // The ask of 0.49995 (50 dollars at 100.01, rounded down to the lot) sits behind 1.0.
    let tape = || vec![trade(400, 1, "100.01", "1.2", false)];
    expect("touch", tape(), &[("100.01", "0.49995")]);
    expect("strict", tape(), &[("100.01", "0.2")]);
    expect("pro_rata", tape(), &[("100.01", "0.2")]);
    let result = run(config("strict"), &[open_book(), tape()].concat());
    assert_eq!(result.pairs[0].cash_quote, "20.002");
    assert_eq!(result.pairs[0].position.to_string(), "-0.2");
}

#[test]
fn the_size_is_rounded_down_to_the_lot() {
    for rule in RULES {
        expect(rule, vec![trade(400, 1, "100.02", "1", false)], &[("100.01", "0.49995")]);
    }
    let result = run(config("strict"), &[open_book(), vec![trade(400, 1, "100.02", "1", false)]].concat());
    assert_eq!(result.pairs[0].cash_quote, "49.9999995");
}

#[test]
fn an_order_that_would_cross_when_it_arrives_is_turned_away() {
    // The strategy asks for 100.00 at 10 ms. At 60 ms the ask comes down to 100.00, so at 110 ms the order would
    // trade at once as a taker. Orders are post-only, so it is refused and nothing fills.
    let fixed = Fixed { bid: quote("100.00", "1"), ask: None };
    let mut lines = open_book();
    lines.push(bbo(60, "btcusd", "99.98", "100.00"));
    lines.push(trade(150, 1, "100.00", "0.2", true));
    lines.push(trade(260, 2, "100.00", "0.2", true));
    for rule in RULES {
        let result = run_with(uncapped(rule), fixed, &lines);
        assert!(result.fills.is_empty(), "queue rule {rule}");
    }
}

#[test]
fn a_quote_inside_the_spread_is_at_the_front() {
    // The best bid is 99.98 when the order arrives, so 100.00 is a better price than anything resting.
    let fixed = Fixed { bid: quote("100.00", "1"), ask: None };
    let mut lines = open_book();
    lines.push(bbo(60, "btcusd", "99.98", "100.00"));
    lines.push(bbo(300, "btcusd", "99.98", "100.01"));
    lines.push(trade(450, 1, "100.00", "0.2", true));
    for rule in RULES {
        let got = maker_fills(&run_with(uncapped(rule), fixed, &lines));
        assert_eq!(got, [("100".to_string(), "0.2".to_string())], "queue rule {rule}");
    }
}

#[test]
fn a_lost_feed_cancels_everything_and_skips_the_window() {
    let tape = || {
        vec![
            gap(300, "closed"),
            // Trades while the feed is down cannot fill anything that was cancelled.
            trade(350, 1, "99.99", "5", true),
            depth(400, BIDS, ASKS),
            // The new order is not live until 500 ms.
            trade(450, 2, "99.99", "5", true),
            trade(600, 3, "99.99", "0.3", true),
        ]
    };
    for rule in RULES {
        expect(rule, tape(), &[("100", "0.3")]);
    }
}

#[test]
fn a_silent_feed_pulls_the_orders() {
    // No Binance.US message at all for more than two seconds counts as a lost feed. The last frame was at 10 ms, so
    // the feed is stale from 2010 ms and the orders are gone from 2110 ms. A trade at 2100 ms is the first sign of
    // life and still fills the order that was being cancelled. One at 2300 ms finds the new order not yet live.
    for rule in RULES {
        expect(rule, vec![trade(2100, 1, "99.99", "0.1", true)], &[("100", "0.1")]);
        expect(rule, vec![trade(2300, 1, "99.99", "5", true)], &[]);
    }
}

#[test]
fn a_quiet_pair_keeps_its_quotes_while_the_rest_of_the_feed_talks() {
    // BTCUSD sends nothing after 10 ms, but another pair keeps the feed alive. The quotes stay, and a trade at
    // 3000 ms fills the order.
    let chatter: Vec<String> = (1..=7).map(|n| bbo(n * 500, "ethusd", "10.00", "10.01")).collect();
    for rule in RULES {
        let mut extra = chatter.clone();
        extra.push(trade(3000, 1, "99.99", "5", true));
        expect(rule, extra, &[("100", "0.5")]);
    }
}

#[test]
fn quotes_end_when_the_robot_stops_quoting() {
    // The cap: a fill of 0.5 at 100.00 is 50 dollars. At 75 (the cap less half an order) the robot unwinds.
    let mut lines = open_book();
    lines.extend([trade(400, 1, "99.99", "0.5", true), trade(500, 2, "99.99", "0.5", true)]);
    for rule in RULES {
        let result = run(config(rule), &lines);
        let kinds: Vec<FillKind> = result.fills.iter().map(|f| f.kind).collect();
        assert_eq!(kinds.first(), Some(&FillKind::Maker), "queue rule {rule}");
    }
}

fn cumulative(result: &engine::result::SessionResult, at: i64) -> i64 {
    result.fills.iter().filter(|f| f.t_us <= at).map(|f| f.qty.0).sum()
}

#[test]
fn for_the_same_order_strict_fills_less_than_pro_rata_and_pro_rata_less_than_touch() {
    let fixed = Fixed { bid: quote("100.00", "1000000"), ask: quote("100.01", "1000000") };
    let mut totals = [0i64; 3];
    for seed in 1..=40 {
        let lines = random_tape(seed, 600);
        let [touch, pro, strict] = RULES.map(|rule| run_with(uncapped(rule), fixed, &lines));
        let times: Vec<i64> = [&touch, &pro, &strict].iter().flat_map(|r| r.fills.iter().map(|f| f.t_us)).collect();
        for t in times {
            let (a, b, c) = (cumulative(&touch, t), cumulative(&pro, t), cumulative(&strict, t));
            assert!(a >= b && b >= c, "seed {seed} at {t}: touch {a}, pro rata {b}, strict {c}");
        }
        for (total, result) in totals.iter_mut().zip([&touch, &pro, &strict]) {
            *total += cumulative(result, i64::MAX);
        }
    }
    // The comparison would pass trivially if the rules never differed.
    assert!(totals[0] > totals[1] && totals[1] > totals[2], "totals {totals:?}");
}

#[test]
fn no_buy_fills_above_its_price_and_no_sell_below_its_price() {
    let fixed = Fixed { bid: quote("100.00", "1000000"), ask: quote("100.01", "1000000") };
    for seed in 1..=20 {
        let lines = random_tape(seed, 400);
        for rule in RULES {
            let result = run_with(uncapped(rule), fixed, &lines);
            assert!(!result.fills.is_empty());
            for fill in &result.fills {
                match fill.side {
                    engine::events::Side::Buy => assert_eq!(fill.price.to_string(), "100"),
                    engine::events::Side::Sell => assert_eq!(fill.price.to_string(), "100.01"),
                }
            }
        }
    }
}

#[test]
fn the_first_fill_comes_at_least_one_latency_after_the_first_book() {
    let fixed = Fixed { bid: quote("100.00", "1000000"), ask: quote("100.01", "1000000") };
    for latency in [0, 100_000, 700_000] {
        for seed in 1..=10 {
            let lines = random_tape(seed, 200);
            let mut config = uncapped("touch");
            config.latency_us = latency;
            let result = run_with(config, fixed, &lines);
            let first = result.fills.first().expect("a fill").t_us;
            assert!(first >= result.start_us + 10_000 + latency, "latency {latency}: first fill at {first}");
        }
    }
}
