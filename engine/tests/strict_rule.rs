//! The strict queue rule and the markouts, checked by hand on a tape small enough to follow.

use engine::fixed::Fx;
use engine::result::{FillKind, SessionResult};
use engine::{Config, Engine, Venue};

const T0_NS: i64 = 1_800_000_000_000_000_000;

fn ns(ms: i64) -> i64 {
    T0_NS + ms * 1_000_000
}

fn depth(ms: i64, bids: &str, asks: &str) -> String {
    format!(
        r#"{{"r":{},"m":{{"stream":"btcusd@depth20@100ms","data":{{"lastUpdateId":1,"bids":{bids},"asks":{asks}}}}}}}"#,
        ns(ms)
    )
}

fn bbo(ms: i64, venue_symbol: &str, bid: &str, ask: &str) -> String {
    format!(
        r#"{{"r":{},"m":{{"stream":"{}@bookTicker","data":{{"u":1,"s":"X","b":"{bid}","B":"1","a":"{ask}","A":"1"}}}}}}"#,
        ns(ms),
        venue_symbol
    )
}

fn trade(ms: i64, id: u64, px: &str, qty: &str, sell_hits_bid: bool) -> String {
    format!(
        r#"{{"r":{},"m":{{"stream":"btcusd@trade","data":{{"t":{id},"p":"{px}","q":"{qty}","m":{sell_hits_bid}}}}}}}"#,
        ns(ms)
    )
}

fn engine() -> Engine {
    let config = Config { pairs: vec!["BTCUSD".into()], ..Config::default() };
    Engine::new(config, "test").unwrap()
}

fn open_book(engine: &mut Engine) {
    engine.feed_line(Venue::Us, &format!(r#"{{"r":{},"gap":"connected"}}"#, ns(0))).unwrap();
    engine.feed_line(Venue::Com, &bbo(0, "btcusdt", "99.99", "100.01")).unwrap();
    let bids = r#"[["100.00","1.0"],["99.99","2.0"]]"#;
    let asks = r#"[["100.01","1.0"],["100.02","2.0"]]"#;
    engine.feed_line(Venue::Us, &depth(10, bids, asks)).unwrap();
}

fn fills(result: &SessionResult) -> Vec<(String, String, FillKind)> {
    result.fills.iter().map(|f| (f.price.to_string(), f.qty.to_string(), f.kind)).collect()
}

#[test]
fn only_trades_at_the_price_move_an_order_up_the_queue() {
    let mut engine = engine();
    open_book(&mut engine);
    // The bid goes live at 110 ms behind 1.0 already resting at 100.00.
    engine.feed_line(Venue::Us, &trade(500, 1, "100.00", "0.8", true)).unwrap();
    engine.feed_line(Venue::Us, &trade(600, 2, "100.00", "0.4", true)).unwrap();
    engine.feed_line(Venue::Us, &trade(700, 3, "100.00", "0.5", true)).unwrap();
    let result = engine.finish();
    // 0.8 uses up 0.8 of the queue, 0.4 uses the last 0.2 and fills 0.2, 0.5 fills the remaining 0.3.
    assert_eq!(
        fills(&result),
        [("100".into(), "0.2".into(), FillKind::Maker), ("100".into(), "0.3".into(), FillKind::Maker)]
    );
    assert_eq!(result.pairs[0].cash_quote, "-50");
    assert_eq!(result.pairs[0].position, Fx::parse("0.5").unwrap());
}

#[test]
fn a_shrinking_book_never_pushes_an_order_forward_past_what_is_visible() {
    let mut engine = engine();
    open_book(&mut engine);
    // The book now shows only 0.1 at our price, so at most 0.1 can be ahead of us.
    engine.feed_line(Venue::Us, &depth(300, r#"[["100.00","0.1"]]"#, r#"[["100.01","1.0"]]"#)).unwrap();
    // A trade 150 ms later is no longer what the shrinking frame was showing.
    engine.feed_line(Venue::Us, &trade(450, 1, "100.00", "0.15", true)).unwrap();
    let result = engine.finish();
    assert_eq!(fills(&result), [("100".into(), "0.05".into(), FillKind::Maker)]);
}

#[test]
fn a_trade_through_the_price_fills_at_the_orders_own_price() {
    let mut engine = engine();
    open_book(&mut engine);
    engine.feed_line(Venue::Us, &trade(400, 1, "99.99", "0.3", true)).unwrap();
    let result = engine.finish();
    assert_eq!(fills(&result), [("100".into(), "0.3".into(), FillKind::Maker)]);
}

#[test]
fn an_order_is_not_live_before_its_latency_has_passed() {
    let mut engine = engine();
    open_book(&mut engine);
    // 50 ms after the book arrived, 100 ms of latency has not passed yet.
    engine.feed_line(Venue::Us, &trade(60, 1, "99.99", "5", true)).unwrap();
    assert!(engine.finish().fills.is_empty());
}

#[test]
fn a_hole_in_trade_ids_is_counted() {
    let mut engine = engine();
    open_book(&mut engine);
    engine.feed_line(Venue::Us, &trade(400, 10, "150", "1", false)).unwrap();
    engine.feed_line(Venue::Us, &trade(500, 14, "150", "1", false)).unwrap();
    assert_eq!(engine.finish().pairs[0].trade_id_holes, 3);
}

#[test]
fn markouts_use_the_pairs_own_mid_and_the_leaders_move() {
    let mut engine = engine();
    open_book(&mut engine);
    engine.feed_line(Venue::Us, &trade(500, 1, "100.00", "1.0", true)).unwrap();
    engine.feed_line(Venue::Us, &trade(600, 2, "100.00", "0.4", true)).unwrap();
    engine.feed_line(Venue::Com, &bbo(1000, "btcusdt", "100.04", "100.06")).unwrap();
    engine.feed_line(Venue::Us, &bbo(1300, "btcusd", "100.02", "100.04")).unwrap();
    engine.feed_line(Venue::Us, &trade(2000, 3, "150", "1", false)).unwrap();
    let result = engine.finish();
    let fill = &result.fills[0];
    assert_eq!((fill.t_us, fill.qty.to_string()), (T0_NS / 1000 + 600_000, "0.4".to_string()));
    // Filled at 100.00. At +100 ms the mid was 100.005, at +1 s it was 100.03.
    assert_eq!(&fill.markout_own_bp[..3], &[Some(0.5), Some(3.0), None]);
    // The leader's mid was 100.00 at the fill, still 100.00 at +100 ms, 100.05 at +1 s.
    assert_eq!(&fill.markout_leader_bp[..3], &[Some(0.0), Some(5.0), None]);
}

#[test]
fn a_full_position_is_flattened_at_the_far_side_with_the_taker_fee() {
    let mut engine = engine();
    open_book(&mut engine);
    // Two fills of 0.5 bring the position to 100 in quote currency, which is the cap.
    engine.feed_line(Venue::Us, &trade(400, 1, "99.00", "0.5", true)).unwrap();
    engine.feed_line(Venue::Us, &trade(600, 2, "99.00", "0.5", true)).unwrap();
    engine.feed_line(Venue::Us, &trade(1000, 3, "50", "1", false)).unwrap();
    let result = engine.finish();
    let kinds: Vec<FillKind> = result.fills.iter().map(|f| f.kind).collect();
    assert_eq!(kinds[..2], [FillKind::Maker, FillKind::Maker]);
    let unwind = &result.fills[2];
    // The bids are 100.00 (1.0 visible); the position of about 1.0 goes there, 0.02 % fee.
    assert_eq!(unwind.kind, FillKind::Unwind);
    assert_eq!(unwind.price, Fx::parse("100").unwrap());
    assert_eq!(result.pairs[0].position, Fx::ZERO);
    assert_eq!(result.pairs[0].taker_fee_quote, "0.02");
    assert_eq!(result.pairs[0].closing_value_quote, "0");
}
