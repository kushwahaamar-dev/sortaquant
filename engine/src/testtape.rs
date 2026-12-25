//! A made-up tape in the recorder's line format, for tests. It is a random walk, not evidence of anything.

use crate::fixed::{Fx, SCALE};
use crate::instrument::Instruments;

pub struct GeneratedTape {
    pub us: Vec<String>,
    pub com: Vec<String>,
}

struct Rng(u64);

impl Rng {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        self.0
    }

    fn below(&mut self, n: u64) -> u64 {
        self.next() % n
    }
}

const START_NS: i64 = 1_798_200_000_000_000_000;
const STEP_NS: i64 = 100_000_000;

fn side_levels(top: i64, step: i64, tick: Fx, unit: Fx, rng: &mut Rng) -> Vec<(Fx, Fx)> {
    (0..5)
        .map(|i| {
            let lots = Fx(unit.0 * (1 + rng.below(8) as i64) / 2);
            (Fx(tick.0 * (top + step * i)), lots)
        })
        .collect()
}

fn array(levels: &[(Fx, Fx)]) -> String {
    let items: Vec<String> = levels.iter().map(|(px, qty)| format!("[\"{px}\",\"{qty}\"]")).collect();
    format!("[{}]", items.join(","))
}

/// `steps` frames, 100 ms apart, for each of `symbols`, with a leader price on the other venue where the pair has one.
pub fn generate(symbols: &[&str], steps: u32, seed: u64) -> GeneratedTape {
    let instruments = Instruments::embedded();
    let mut rng = Rng(seed.max(1));
    let mut us = vec![format!("{{\"r\": {START_NS}, \"gap\": \"connected\"}}")];
    let mut com = us.clone();
    let mut mids = vec![10_000i64; symbols.len()];
    let mut trade_ids = vec![1_000u64; symbols.len()];
    for step in 0..i64::from(steps) {
        for (n, symbol) in symbols.iter().enumerate() {
            let index = instruments.pair_by_symbol(symbol).expect("a pair on the list");
            let instrument = &instruments.list[index];
            let stream = symbol.to_ascii_lowercase();
            let r = START_NS + step * STEP_NS + (n as i64) * 10_000;
            mids[n] += rng.below(3) as i64 - 1;
            let half = 1 + rng.below(2) as i64;
            let (bid, ask) = (mids[n] - half, mids[n] + half);
            let price = Fx(instrument.tick.0 * mids[n]);
            let unit = Fx(i64::try_from(i128::from(50 * SCALE) * i128::from(SCALE) / i128::from(price.0)).unwrap() / 2)
                .round_down_to(instrument.lot);
            let bids = side_levels(bid, -1, instrument.tick, unit, &mut rng);
            let asks = side_levels(ask, 1, instrument.tick, unit, &mut rng);
            if let Some(leader) = &instrument.leader {
                let wobble = rng.below(3) as i64 - 1;
                let (lb, la) =
                    (Fx(instrument.tick.0 * (mids[n] + wobble - 1)), Fx(instrument.tick.0 * (mids[n] + wobble + 1)));
                com.push(format!(
                    "{{\"r\":{},\"m\":{{\"stream\":\"{}@bookTicker\",\"data\":{{\"u\":1,\"s\":\"{leader}\",\"b\":\"{lb}\",\"B\":\"1\",\"a\":\"{la}\",\"A\":\"1\"}}}}}}",
                    r + 1000,
                    leader.to_ascii_lowercase()
                ));
            }
            us.push(format!(
                "{{\"r\":{},\"m\":{{\"stream\":\"{stream}@bookTicker\",\"data\":{{\"u\":1,\"s\":\"{symbol}\",\"b\":\"{}\",\"B\":\"{}\",\"a\":\"{}\",\"A\":\"{}\"}}}}}}",
                r + 2000, bids[0].0, bids[0].1, asks[0].0, asks[0].1
            ));
            us.push(format!(
                "{{\"r\":{},\"m\":{{\"stream\":\"{stream}@depth20@100ms\",\"data\":{{\"lastUpdateId\":1,\"bids\":{},\"asks\":{}}}}}}}",
                r + 3000, array(&bids), array(&asks)
            ));
            if rng.below(10) < 4 {
                let sell_hits_bid = rng.below(2) == 0;
                let (px, _) = if sell_hits_bid { bids[0] } else { asks[0] };
                let qty = Fx(unit.0 * (1 + rng.below(3) as i64) / 2).round_down_to(instrument.lot);
                trade_ids[n] += 1;
                us.push(format!(
                    "{{\"r\":{},\"m\":{{\"stream\":\"{stream}@trade\",\"data\":{{\"e\":\"trade\",\"t\":{},\"p\":\"{px}\",\"q\":\"{qty}\",\"m\":{sell_hits_bid}}}}}}}",
                    r + 4000, trade_ids[n]
                ));
            }
        }
    }
    GeneratedTape { us, com }
}
