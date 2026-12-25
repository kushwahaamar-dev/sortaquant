//! The cash ledger against the fill rows, on random tapes, for every strategy, queue rule and fee season.
//! The engine keeps cash as it goes. This rebuilds it from the rows and the published fee table and compares.

mod common;

use engine::config::FeeSeason;
use engine::instrument::Instruments;
use engine::result::{FillKind, SessionResult};
use engine::testtape::generate;
use engine::{replay, tape::owned, Venue};

/// A decimal string with up to 16 decimals, in units of 1e-16.
fn e16(text: &str) -> i128 {
    let negative = text.starts_with('-');
    let unsigned = text.trim_start_matches('-');
    let (whole, frac) = unsigned.split_once('.').unwrap_or((unsigned, ""));
    let value = whole.parse::<i128>().unwrap() * 10i128.pow(16) + format!("{frac:0<16}").parse::<i128>().unwrap();
    if negative {
        -value
    } else {
        value
    }
}

fn session(config: &str, seed: u64) -> SessionResult {
    let tape = generate(&["BTCUSD", "ETHUSDT", "USDCUSD", "SOLUSD"], 1500, seed);
    let json = replay(config, "t", vec![(Venue::Us, owned(tape.us)), (Venue::Com, owned(tape.com))]).unwrap();
    serde_json::from_str(&json).unwrap()
}

#[test]
fn money_in_equals_money_out_for_every_configuration() {
    let instruments = Instruments::embedded();
    let mut rows_checked = 0;
    for strategy in ["plain", "calm", "coin"] {
        for rule in ["touch", "pro_rata", "strict"] {
            for (season, name) in [(FeeSeason::MakingIsFree, "making_is_free"), (FeeSeason::January2027, "january2027")]
            {
                let config = format!(
                    r#"{{"strategy": "{strategy}", "queue_rule": "{rule}", "fees": "{name}", "calm_max_range_bp": 1000.0, "coin_share": 0.7, "seed": 3}}"#
                );
                let result = session(&config, 5);
                for pair in &result.pairs {
                    let index = instruments.pair_by_symbol(&pair.symbol).unwrap();
                    let (maker_ppm, taker_ppm) = season.rates_ppm(instruments.list[index].fee_class);
                    let (mut cash, mut position, mut maker_fees, mut taker_fees) = (0i128, 0i64, 0i128, 0i128);
                    let mut bought = 0i128;
                    let mut sold = 0i128;
                    for row in result.fills.iter().filter(|f| f.pair == pair.symbol) {
                        let notional = row.price.times(row.qty);
                        let (ppm, total) = match row.kind {
                            FillKind::Maker => (maker_ppm, &mut maker_fees),
                            FillKind::Unwind => (taker_ppm, &mut taker_fees),
                        };
                        let fee = notional * i128::from(ppm) / 1_000_000;
                        assert_eq!(e16(&row.fee_quote), fee, "{strategy} {rule} {name} {}", pair.symbol);
                        *total += fee;
                        cash -= i128::from(row.side.sign()) * notional + fee;
                        position += row.side.sign() * row.qty.0;
                        match row.side {
                            engine::events::Side::Buy => bought += notional,
                            engine::events::Side::Sell => sold += notional,
                        }
                        assert_eq!(row.position_after.0, position);
                        rows_checked += 1;
                    }
                    assert_eq!(e16(&pair.cash_quote), sold - bought - maker_fees - taker_fees);
                    assert_eq!(e16(&pair.cash_quote), cash);
                    assert_eq!(e16(&pair.maker_fee_quote), maker_fees);
                    assert_eq!(e16(&pair.taker_fee_quote), taker_fees);
                    assert_eq!(pair.position.0, position);
                    assert_eq!(e16(&pair.net_quote), e16(&pair.cash_quote) + e16(&pair.closing_value_quote));
                    if maker_ppm == 0 {
                        assert_eq!(maker_fees, 0);
                    }
                }
            }
        }
    }
    assert!(rows_checked > 2000, "only {rows_checked} rows checked");
}

#[test]
fn the_inventory_stays_near_the_cap_and_unwinds_are_taker_fills_that_shrink_it() {
    let result = session("{}", 8);
    let cap = 100.0 + 50.0;
    let mut unwinds = 0;
    for row in &result.fills {
        let value = row.position_after.to_f64().abs() * row.price.to_f64();
        let usd_like = ["BTCUSD", "ETHUSDT", "USDCUSD", "SOLUSD"].contains(&row.pair.as_str());
        assert!(usd_like);
        assert!(value <= cap * 1.01, "{} holds {value} after a fill at {}", row.pair, row.t_us);
        if row.kind == FillKind::Unwind {
            unwinds += 1;
            let before = row.position_after.0 - row.side.sign() * row.qty.0;
            assert!(row.position_after.0.abs() < before.abs(), "an unwind must shrink the position");
        }
    }
    assert!(unwinds > 0);
}
