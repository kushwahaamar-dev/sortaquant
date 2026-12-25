//! The session file and the generated tape: accounting, determinism, schema.

use std::path::PathBuf;

use engine::layout::{Index, IndexEntry, INDEX_FORMAT, INDEX_VERSION};
use engine::result::{FillKind, SessionResult};
use engine::testtape::generate;
use engine::{replay, Venue};
use schemars::schema_for;
use serde_json::Value;

fn repo(path: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join(path)
}

fn run(config: &str, seed: u64) -> String {
    let tape = generate(&["BTCUSD", "ETHUSDT", "USDCUSD"], 3000, seed);
    replay(config, "test-hash", vec![(Venue::Us, tape.us.into_iter()), (Venue::Com, tape.com.into_iter())]).unwrap()
}

/// A decimal string with up to 16 decimals, in units of 1e-16.
fn e16(text: &str) -> i128 {
    let negative = text.starts_with('-');
    let (whole, frac) = text.trim_start_matches('-').split_once('.').unwrap_or((text.trim_start_matches('-'), ""));
    let value = whole.parse::<i128>().unwrap() * 10i128.pow(16) + format!("{frac:0<16}").parse::<i128>().unwrap();
    if negative {
        -value
    } else {
        value
    }
}

#[test]
fn the_same_input_gives_the_same_bytes() {
    assert_eq!(run("{}", 7), run("{}", 7));
    assert_ne!(run("{}", 7), run("{}", 8));
}

#[test]
fn the_bytes_match_the_golden_hash_that_python_and_the_page_are_held_to() {
    use sha2::{Digest, Sha256};
    let hash: String = Sha256::digest(run("{}", 7).as_bytes()).iter().map(|b| format!("{b:02x}")).collect();
    let path = repo("engine/tests/golden/session-seed7.sha256");
    if std::env::var("SQ_UPDATE_GOLDEN").is_ok() {
        std::fs::write(&path, format!("{hash}\n")).unwrap();
    }
    assert_eq!(
        std::fs::read_to_string(&path).unwrap().trim(),
        hash,
        "run with SQ_UPDATE_GOLDEN=1 if the change is meant"
    );
}

#[test]
fn cash_and_position_follow_from_the_fill_rows() {
    let result: SessionResult = serde_json::from_str(&run("{}", 7)).unwrap();
    assert!(result.fills.len() > 20, "the generated tape should produce fills, got {}", result.fills.len());
    assert!(result.fills.iter().any(|f| f.kind == FillKind::Unwind), "and at least one unwind");
    for pair in &result.pairs {
        let rows = result.fills.iter().filter(|f| f.pair == pair.symbol);
        let mut cash = 0i128;
        let mut position = 0i64;
        let mut fees = 0i128;
        for row in rows {
            let notional = row.price.times(row.qty);
            let fee = e16(&row.fee_quote);
            cash -= i128::from(row.side.sign()) * notional + fee;
            position += row.side.sign() * row.qty.0;
            fees += fee;
            assert_eq!(row.position_after.0, position);
        }
        assert_eq!(e16(&pair.cash_quote), cash, "{}", pair.symbol);
        assert_eq!(pair.position.0, position, "{}", pair.symbol);
        assert_eq!(e16(&pair.maker_fee_quote) + e16(&pair.taker_fee_quote), fees, "{}", pair.symbol);
        assert_eq!(e16(&pair.net_quote), e16(&pair.cash_quote) + e16(&pair.closing_value_quote));
    }
}

#[test]
fn makers_pay_nothing_in_the_free_season_and_something_in_january() {
    let free: SessionResult = serde_json::from_str(&run("{}", 7)).unwrap();
    assert!(free.pairs.iter().all(|p| p.maker_fee_quote == "0"));
    let january: SessionResult = serde_json::from_str(&run(r#"{"fees": "january2027"}"#, 7)).unwrap();
    let bitcoin = january.pairs.iter().find(|p| p.symbol == "BTCUSD").unwrap();
    let stable = january.pairs.iter().find(|p| p.symbol == "USDCUSD").unwrap();
    assert_ne!(bitcoin.maker_fee_quote, "0");
    assert_eq!(stable.maker_fee_quote, "0");
}

#[test]
fn minute_rows_cover_the_session_and_quotes_fit_inside_their_minute() {
    let result: SessionResult = serde_json::from_str(&run("{}", 7)).unwrap();
    let btc: Vec<_> = result.minutes.iter().filter(|m| m.pair == "BTCUSD").collect();
    assert!(btc.len() >= 5, "300 s of tape spans at least five UTC minutes");
    for row in &result.minutes {
        assert!(row.bid_quote_us <= 60_000_000 && row.ask_quote_us <= 60_000_000);
        assert_eq!(row.minute_us % 60_000_000, 0);
    }
    let quoted: i64 = btc.iter().map(|m| m.bid_quote_us).sum();
    assert!(quoted > 200_000_000, "the robot should be quoting most of the time, got {quoted} us");
    let fills: u32 = btc.iter().map(|m| m.maker_fills).sum();
    assert_eq!(fills, result.pairs.iter().find(|p| p.symbol == "BTCUSD").unwrap().maker_fills);
}

#[test]
fn a_dropped_connection_pulls_the_quotes_until_depth_returns() {
    let tape = generate(&["BTCUSD"], 600, 3);
    let mut us = tape.us;
    let cut = us.len() / 2;
    let when = us[cut].split(',').next().unwrap().trim_start_matches("{\"r\":").to_string();
    us.insert(cut, format!(r#"{{"r":{when},"gap":"closed"}}"#));
    let json = replay("{}", "t", vec![(Venue::Us, us.into_iter()), (Venue::Com, tape.com.into_iter())]).unwrap();
    let result: SessionResult = serde_json::from_str(&json).unwrap();
    let us_feed = &result.feed[0];
    assert_eq!(us_feed.gaps.len(), 2);
    assert_eq!(us_feed.gaps[1].reason, "closed");
    assert!(result.minutes.iter().any(|m| m.stale_us > 0));
}

fn check_schema(name: &str, schema: &schemars::Schema) {
    let text = serde_json::to_string_pretty(schema).unwrap() + "\n";
    let path = repo(&format!("schema/{name}"));
    if std::env::var("SQ_UPDATE_SCHEMA").is_ok() {
        std::fs::write(&path, &text).unwrap();
    }
    assert_eq!(std::fs::read_to_string(&path).unwrap(), text, "{name} is out of date; run with SQ_UPDATE_SCHEMA=1");
}

#[test]
fn the_committed_schemas_match_the_types() {
    check_schema("session-1.schema.json", &schema_for!(SessionResult));
    check_schema("index-1.schema.json", &schema_for!(Index));
}

fn validate(schema_file: &str, document: &Value) {
    let schema: Value = serde_json::from_str(&std::fs::read_to_string(repo(schema_file)).unwrap()).unwrap();
    let validator = jsonschema::validator_for(&schema).unwrap();
    let errors: Vec<String> = validator.iter_errors(document).map(|e| e.to_string()).take(5).collect();
    assert!(errors.is_empty(), "{errors:?}");
}

#[test]
fn generated_sessions_and_the_real_example_satisfy_the_schema() {
    let generated: Value = serde_json::from_str(&run("{}", 7)).unwrap();
    validate("schema/session-1.schema.json", &generated);
    let example: Value =
        serde_json::from_str(&std::fs::read_to_string(repo("examples/session-1.example.json")).unwrap()).unwrap();
    validate("schema/session-1.schema.json", &example);
    let typed: SessionResult = serde_json::from_value(example).unwrap();
    assert_eq!(typed.format, "sortaquant-session");
    assert_eq!(typed.version, 1);
}

#[test]
fn a_session_that_breaks_the_format_is_rejected_by_the_schema() {
    let mut broken: Value = serde_json::from_str(&run("{}", 7)).unwrap();
    broken["fills"][0]["side"] = Value::from("sideways");
    let schema: Value =
        serde_json::from_str(&std::fs::read_to_string(repo("schema/session-1.schema.json")).unwrap()).unwrap();
    assert!(!jsonschema::validator_for(&schema).unwrap().is_valid(&broken));
}

#[test]
fn the_index_entry_describes_a_session() {
    let result: SessionResult = serde_json::from_str(&run("{}", 7)).unwrap();
    let index = Index { format: INDEX_FORMAT.into(), version: INDEX_VERSION, sessions: vec![IndexEntry::of(&result)] };
    let value = serde_json::to_value(&index).unwrap();
    validate("schema/index-1.schema.json", &value);
    assert_eq!(index.sessions[0].path, "sessions/2026/12/25/1200.json");
}

#[test]
fn strategies_and_queue_rules_that_are_not_built_say_so() {
    for config in [r#"{"strategy": "brain"}"#, r#"{"strategy": "coin"}"#, r#"{"queue_rule": "touch"}"#] {
        let err = engine::Engine::new(engine::Config::from_json(config).unwrap(), "t").err().unwrap();
        assert!(err.to_string().starts_with("not built yet"), "{err}");
    }
}
