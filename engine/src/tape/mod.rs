//! The recorder's line format: `{"r": receive ns, "m": {"stream", "data"}}` or `{"r": ns, "gap": reason}`.
//! Which venue a line belongs to is known from the folder it was recorded in.

use serde::Deserialize;
use serde_json::value::RawValue;

use crate::error::{Error, Result};
use crate::events::{Event, Level, Venue};
use crate::fixed::Fx;
use crate::instrument::Instruments;

mod fast;

#[derive(Deserialize)]
struct Line<'a> {
    r: i64,
    #[serde(borrow)]
    m: Option<Message<'a>>,
    #[serde(borrow)]
    gap: Option<&'a str>,
}

#[derive(Deserialize)]
struct Message<'a> {
    #[serde(borrow)]
    stream: &'a str,
    #[serde(borrow)]
    data: &'a RawValue,
}

#[derive(Deserialize)]
struct DepthData<'a> {
    #[serde(borrow)]
    bids: Vec<[&'a str; 2]>,
    #[serde(borrow)]
    asks: Vec<[&'a str; 2]>,
}

#[derive(Deserialize)]
struct BookTickerData<'a> {
    b: &'a str,
    #[serde(rename = "B")]
    bid_qty: &'a str,
    a: &'a str,
    #[serde(rename = "A")]
    ask_qty: &'a str,
}

#[derive(Deserialize)]
struct TradeData<'a> {
    t: u64,
    p: &'a str,
    q: &'a str,
    m: bool,
}

fn levels(raw: &[[&str; 2]]) -> Result<Vec<Level>> {
    raw.iter().map(|[px, qty]| Ok(Level { px: Fx::parse(px)?, qty: Fx::parse(qty)? })).collect()
}

fn from_json<'a, T: Deserialize<'a>>(raw: &'a RawValue) -> Result<T> {
    serde_json::from_str(raw.get()).map_err(|e| Error::Parse(e.to_string()))
}

/// Turns one recorded line into an event. Lines the study does not use give `None`.
pub fn parse_line(venue: Venue, line: &str, instruments: &Instruments) -> Result<Option<Event>> {
    match fast::parse(venue, line, instruments) {
        fast::Parsed::Event(event) => Ok(Some(event)),
        fast::Parsed::Unused => Ok(None),
        fast::Parsed::Unsure => parse_line_with_serde(venue, line, instruments),
    }
}

/// The slow and general reader. `fast` handles the recorder's usual lines and hands anything else to this.
fn parse_line_with_serde(venue: Venue, line: &str, instruments: &Instruments) -> Result<Option<Event>> {
    let parsed: Line = serde_json::from_str(line).map_err(|e| Error::Parse(e.to_string()))?;
    let ts = parsed.r / 1000;
    if let Some(reason) = parsed.gap {
        return Ok(Some(Event::Gap { ts, venue, reason: reason.to_string() }));
    }
    let Some(message) = parsed.m else { return Err(Error::Parse("line has neither m nor gap".into())) };
    let Some((symbol, kind)) = message.stream.split_once('@') else {
        return Err(Error::Parse(format!("odd stream name {:?}", message.stream)));
    };
    match (venue, kind) {
        (Venue::Us, "depth20@100ms") => {
            let Some(pair) = instruments.pair_by_stream(symbol) else { return Ok(None) };
            let data: DepthData = from_json(message.data)?;
            Ok(Some(Event::Depth { ts, pair, bids: levels(&data.bids)?, asks: levels(&data.asks)? }))
        }
        (Venue::Us, "bookTicker") => {
            let Some(pair) = instruments.pair_by_stream(symbol) else { return Ok(None) };
            let data: BookTickerData = from_json(message.data)?;
            let bid = Level { px: Fx::parse(data.b)?, qty: Fx::parse(data.bid_qty)? };
            let ask = Level { px: Fx::parse(data.a)?, qty: Fx::parse(data.ask_qty)? };
            Ok(Some(Event::Bbo { ts, pair, bid, ask }))
        }
        (Venue::Us, "trade") => {
            let Some(pair) = instruments.pair_by_stream(symbol) else { return Ok(None) };
            let data: TradeData = from_json(message.data)?;
            Ok(Some(Event::Trade {
                ts,
                pair,
                id: data.t,
                px: Fx::parse(data.p)?,
                qty: Fx::parse(data.q)?,
                buyer_is_maker: data.m,
            }))
        }
        (Venue::Com, "bookTicker") => {
            let Some(leader) = instruments.leader_by_stream(symbol) else { return Ok(None) };
            let data: BookTickerData = from_json(message.data)?;
            Ok(Some(Event::Leader { ts, leader, bid: Fx::parse(data.b)?, ask: Fx::parse(data.a)? }))
        }
        _ => Ok(None),
    }
}

/// Where recorded lines come from. Each call gives the next line, valid until the next call, so a reader can
/// reuse one buffer for a whole file.
pub trait LineSource {
    fn next_line(&mut self) -> Option<&str>;
}

/// Lines that are already in memory as strings, for tests and for callers that hold them anyway.
pub struct Owned<I> {
    iter: I,
    line: String,
}

pub fn owned<L: IntoIterator<Item = String>>(lines: L) -> Owned<L::IntoIter> {
    Owned { iter: lines.into_iter(), line: String::new() }
}

impl<I: Iterator<Item = String>> LineSource for Owned<I> {
    fn next_line(&mut self) -> Option<&str> {
        self.line = self.iter.next()?;
        Some(&self.line)
    }
}

/// Merges per-venue line streams, each already in receive order, into one stream in receive order.
/// Lines that fail to parse come out as errors, in place, so the caller can count them.
pub struct Merge<'a, S: LineSource> {
    instruments: &'a Instruments,
    sources: Vec<(Venue, S)>,
    heads: Vec<Option<Result<Event>>>,
}

pub fn merge<S: LineSource>(sources: Vec<(Venue, S)>, instruments: &Instruments) -> Merge<'_, S> {
    let heads = sources.iter().map(|_| None).collect();
    let mut merged = Merge { instruments, sources, heads };
    for i in 0..merged.sources.len() {
        merged.refill(i);
    }
    merged
}

impl<S: LineSource> Merge<'_, S> {
    fn refill(&mut self, i: usize) {
        let (venue, source) = &mut self.sources[i];
        self.heads[i] = loop {
            let Some(line) = source.next_line() else { break None };
            if let Some(parsed) = parse_line(*venue, line, self.instruments).transpose() {
                break Some(parsed);
            }
        };
    }
}

impl<S: LineSource> Iterator for Merge<'_, S> {
    type Item = Result<Event>;

    fn next(&mut self) -> Option<Result<Event>> {
        let key = |head: &Option<Result<Event>>| match head {
            Some(Ok(event)) => Some(event.ts()),
            Some(Err(_)) => Some(i64::MIN),
            None => None,
        };
        let mut best: Option<(usize, i64)> = None;
        for (i, head) in self.heads.iter().enumerate() {
            if let Some(ts) = key(head) {
                if best.is_none_or(|(_, b)| ts < b) {
                    best = Some((i, ts));
                }
            }
        }
        let (i, _) = best?;
        let out = self.heads[i].take();
        self.refill(i);
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const DEPTH: &str = r#"{"r":1798194149784791000,"m":{"stream":"btcusd@depth20@100ms","data":{"lastUpdateId":3,"bids":[["50437.89000000","0.00037000"],["50437.81000000","0.00003000"]],"asks":[["50438.33000000","0.00003000"]]}}}"#;
    const BOOK: &str = r#"{"r":1798194149782953000,"m":{"stream":"btcusdt@bookTicker","data":{"u":1,"s":"BTCUSDT","b":"50437.89000000","B":"0.00037000","a":"50438.33000000","A":"0.00003000"}}}"#;
    const TRADE: &str = r#"{"r":1798194150088279000,"m":{"stream":"btcusd@trade","data":{"e":"trade","E":1798194149962,"s":"BTCUSD","t":93405261,"p":"50416.34000000","q":"0.00038000","T":1798194149962,"m":true,"M":true}}}"#;
    const GAP: &str = r#"{"r": 1798194149735370000, "gap": "connected"}"#;

    #[test]
    fn reads_each_kind_of_line() {
        let ins = Instruments::embedded();
        let pair = ins.pair_by_symbol("BTCUSD").unwrap();
        match parse_line(Venue::Us, DEPTH, &ins).unwrap().unwrap() {
            Event::Depth { ts, pair: p, bids, asks } => {
                assert_eq!((ts, p, bids.len(), asks.len()), (1_798_194_149_784_791, pair, 2, 1));
                assert_eq!(bids[0].px, Fx::parse("50437.89").unwrap());
            }
            other => panic!("{other:?}"),
        }
        assert!(matches!(parse_line(Venue::Us, BOOK, &ins).unwrap(), Some(Event::Bbo { .. })));
        assert!(matches!(
            parse_line(Venue::Us, TRADE, &ins).unwrap(),
            Some(Event::Trade { id: 93_405_261, buyer_is_maker: true, .. })
        ));
        assert!(matches!(parse_line(Venue::Com, BOOK, &ins).unwrap(), Some(Event::Leader { .. })));
        assert!(matches!(parse_line(Venue::Com, GAP, &ins).unwrap(), Some(Event::Gap { venue: Venue::Com, .. })));
    }

    #[test]
    fn ignores_streams_it_does_not_use_and_rejects_garbage() {
        let ins = Instruments::embedded();
        assert_eq!(parse_line(Venue::Com, TRADE, &ins).unwrap(), None);
        let unknown = BOOK.replace("btcusdt@", "shibusdt@");
        assert_eq!(parse_line(Venue::Us, &unknown, &ins).unwrap(), None);
        assert!(parse_line(Venue::Us, r#"{"r":1,"m":{"stream":"btcusd@trade","da"#, &ins).is_err());
    }

    #[test]
    fn merge_orders_by_receive_time_across_venues() {
        let ins = Instruments::embedded();
        let us = vec![DEPTH.to_string(), TRADE.to_string()];
        let com = vec![BOOK.to_string()];
        let kinds: Vec<&str> = merge(vec![(Venue::Us, owned(us)), (Venue::Com, owned(com))], &ins)
            .map(|e| match e.unwrap() {
                Event::Depth { .. } => "depth",
                Event::Leader { .. } => "leader",
                Event::Trade { .. } => "trade",
                _ => "other",
            })
            .collect();
        assert_eq!(kinds, ["leader", "depth", "trade"]);
    }

    #[test]
    fn the_fast_reader_agrees_with_the_general_one() {
        let ins = Instruments::embedded();
        let tape = crate::testtape::generate(&["BTCUSD", "ETHUSDT", "USDCUSD"], 300, 5);
        let mut checked = 0;
        for (venue, lines) in [(Venue::Us, &tape.us), (Venue::Com, &tape.com)] {
            for line in
                lines.iter().chain([&DEPTH.to_string(), &BOOK.to_string(), &TRADE.to_string(), &GAP.to_string()])
            {
                let slow = parse_line_with_serde(venue, line, &ins).unwrap();
                match fast::parse(venue, line, &ins) {
                    fast::Parsed::Event(event) => assert_eq!(Some(event), slow, "{line}"),
                    fast::Parsed::Unused => assert_eq!(slow, None, "{line}"),
                    fast::Parsed::Unsure => assert!(line.contains("gap"), "the fast reader gave up on {line}"),
                }
                checked += 1;
            }
        }
        assert!(checked > 2000);
    }

    #[test]
    fn the_fast_reader_gives_up_on_anything_odd_and_the_general_reader_decides() {
        let ins = Instruments::embedded();
        let spaced = TRADE.replace("\"m\":true,\"M\":true", "\"m\": true");
        assert!(matches!(fast::parse(Venue::Us, &spaced, &ins), fast::Parsed::Unsure));
        assert!(matches!(parse_line(Venue::Us, &spaced, &ins), Ok(Some(Event::Trade { buyer_is_maker: true, .. }))));
        let long_decimals = BOOK.replace("50437.89000000", "50437.891234567");
        assert!(matches!(parse_line(Venue::Com, &long_decimals, &ins), Ok(Some(Event::Leader { .. }))));
        let cut = &TRADE[..TRADE.len() - 9];
        assert!(parse_line(Venue::Us, cut, &ins).is_err());
    }
}
