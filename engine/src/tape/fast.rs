//! A reader for the recorder's usual lines that does no general JSON work. The recorder writes these lines
//! compactly and the exchange's field order does not change. Anything that does not look exactly like that is
//! reported as `Unsure` and goes to the general reader, so a surprise costs time and not correctness.

use crate::events::{Event, Level, Venue};
use crate::fixed::{Fx, SCALE};
use crate::instrument::Instruments;

pub enum Parsed {
    Event(Event),
    /// A well-formed line for a stream or symbol the study does not use.
    Unused,
    Unsure,
}

struct Cursor<'a> {
    bytes: &'a [u8],
    at: usize,
}

impl Cursor<'_> {
    fn eat(&mut self, text: &str) -> Option<()> {
        let end = self.at + text.len();
        (self.bytes.get(self.at..end)? == text.as_bytes()).then(|| self.at = end)
    }

    fn skip_past(&mut self, text: &str) -> Option<()> {
        let needle = text.as_bytes();
        let found = self.bytes[self.at..].windows(needle.len()).position(|w| w == needle)?;
        self.at += found + needle.len();
        Some(())
    }

    fn peek(&self) -> Option<u8> {
        self.bytes.get(self.at).copied()
    }

    fn digits(&mut self) -> Option<u64> {
        let start = self.at;
        let mut value = 0u64;
        while let Some(d) = self.peek().filter(u8::is_ascii_digit) {
            value = value.checked_mul(10)?.checked_add(u64::from(d - b'0'))?;
            self.at += 1;
        }
        (self.at > start).then_some(value)
    }

    /// A decimal number up to the quote that follows it, which is left unread. Digits past the eighth decimal
    /// are dropped, as `Fx::parse` does.
    fn decimal(&mut self) -> Option<Fx> {
        let whole = i64::try_from(self.digits()?).ok()?;
        let mut units = 0i64;
        let mut places = 0;
        if self.peek() == Some(b'.') {
            self.at += 1;
            if let Some(units) = self.eight_decimals() {
                return Some(Fx(whole.checked_mul(SCALE)?.checked_add(units)?));
            }
            while let Some(d) = self.peek().filter(u8::is_ascii_digit) {
                if places < 8 {
                    units = units * 10 + i64::from(d - b'0');
                    places += 1;
                }
                self.at += 1;
            }
        }
        units *= 10i64.pow(8 - places);
        Some(Fx(whole.checked_mul(SCALE)?.checked_add(units)?))
    }

    /// The exchange writes prices and sizes with exactly eight decimals, so read those in one go when they are there.
    fn eight_decimals(&mut self) -> Option<i64> {
        const ONES: u64 = 0x0101_0101_0101_0101;
        let chunk: [u8; 8] = self.bytes.get(self.at..self.at + 8)?.try_into().ok()?;
        let word = u64::from_le_bytes(chunk);
        let all_digits =
            (word & (ONES * 0xF0)) == ONES * 0x30 && (word.wrapping_add(ONES * 0x06) & (ONES * 0xF0)) == ONES * 0x30;
        if !all_digits || self.bytes.get(self.at + 8).is_some_and(u8::is_ascii_digit) {
            return None;
        }
        let word = word - ONES * 0x30;
        let word = word.wrapping_mul(10).wrapping_add(word >> 8);
        let pairs = ((word & 0x0000_00FF_0000_00FF).wrapping_mul(100 + (1_000_000 << 32))
            + ((word >> 16) & 0x0000_00FF_0000_00FF).wrapping_mul(1 + (10_000 << 32)))
            >> 32;
        self.at += 8;
        Some(pairs as i64)
    }

    fn level(&mut self) -> Option<Level> {
        self.eat("[\"")?;
        let px = self.decimal()?;
        self.eat("\",\"")?;
        let qty = self.decimal()?;
        self.eat("\"]")?;
        Some(Level { px, qty })
    }

    /// The levels of one side, from just after the opening bracket to just after the closing one.
    fn levels(&mut self) -> Option<Vec<Level>> {
        let mut out = Vec::with_capacity(20);
        if self.peek() == Some(b']') {
            self.at += 1;
            return Some(out);
        }
        loop {
            out.push(self.level()?);
            match self.peek()? {
                b',' => self.at += 1,
                b']' => {
                    self.at += 1;
                    return Some(out);
                }
                _ => return None,
            }
        }
    }
}

pub fn parse(venue: Venue, line: &str, instruments: &Instruments) -> Parsed {
    match parse_inner(venue, line, instruments) {
        Some(parsed) => parsed,
        None => Parsed::Unsure,
    }
}

fn parse_inner(venue: Venue, line: &str, instruments: &Instruments) -> Option<Parsed> {
    if !line.ends_with("}}}") {
        return None;
    }
    let mut c = Cursor { bytes: line.as_bytes(), at: 0 };
    c.eat("{\"r\":")?;
    let ts = i64::try_from(c.digits()?).ok()? / 1000;
    c.eat(",\"m\":{\"stream\":\"")?;
    let stream_start = c.at;
    c.skip_past("\",\"data\":{")?;
    let stream = &line[stream_start..c.at - "\",\"data\":{".len()];
    let (symbol, kind) = stream.split_once('@')?;
    let event = match (venue, kind) {
        (Venue::Us, "depth20@100ms") => {
            let Some(pair) = instruments.pair_by_stream(symbol) else { return Some(Parsed::Unused) };
            c.skip_past("\"bids\":[")?;
            let bids = c.levels()?;
            c.eat(",\"asks\":[")?;
            let asks = c.levels()?;
            Event::Depth { ts, pair, bids, asks }
        }
        (Venue::Us, "bookTicker") => {
            let Some(pair) = instruments.pair_by_stream(symbol) else { return Some(Parsed::Unused) };
            let (bid, ask) = book_ticker(&mut c, true)?;
            Event::Bbo { ts, pair, bid, ask }
        }
        (Venue::Us, "trade") => {
            let Some(pair) = instruments.pair_by_stream(symbol) else { return Some(Parsed::Unused) };
            c.skip_past(",\"t\":")?;
            let id = c.digits()?;
            c.eat(",\"p\":\"")?;
            let px = c.decimal()?;
            c.eat("\",\"q\":\"")?;
            let qty = c.decimal()?;
            c.skip_past(",\"m\":")?;
            let buyer_is_maker = if c.eat("true").is_some() {
                true
            } else {
                c.eat("false")?;
                false
            };
            Event::Trade { ts, pair, id, px, qty, buyer_is_maker }
        }
        (Venue::Com, "bookTicker") => {
            let Some(leader) = instruments.leader_by_stream(symbol) else { return Some(Parsed::Unused) };
            let (bid, ask) = book_ticker(&mut c, false)?;
            Event::Leader { ts, leader, bid: bid.px, ask: ask.px }
        }
        _ => return Some(Parsed::Unused),
    };
    Some(Parsed::Event(event))
}

/// The best bid and ask of a `bookTicker` message. A leader's sizes are never used, so they are not read.
fn book_ticker(c: &mut Cursor, sizes: bool) -> Option<(Level, Level)> {
    c.skip_past(",\"b\":\"")?;
    let bid = c.decimal()?;
    c.eat("\",\"B\":\"")?;
    let bid_qty = if sizes { c.decimal()? } else { Fx::ZERO };
    if sizes {
        c.eat("\",\"a\":\"")?;
    } else {
        c.skip_past("\",\"a\":\"")?;
    }
    let ask = c.decimal()?;
    c.eat("\",\"A\":\"")?;
    let ask_qty = if sizes { c.decimal()? } else { Fx::ZERO };
    Some((Level { px: bid, qty: bid_qty }, Level { px: ask, qty: ask_qty }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn decimals_read_the_same_as_the_general_parser() {
        let mut state = 0x2545_F491_4F6C_DD1Du64;
        let mut texts =
            vec!["0.00000001".to_string(), "99999999.99999999".into(), "5".into(), "0.5".into(), "12.123456789".into()];
        for _ in 0..2000 {
            state ^= state << 13;
            state ^= state >> 7;
            state ^= state << 17;
            texts.push(format!("{}.{:08}", state % 1_000_000, (state >> 20) % 100_000_000));
        }
        for text in texts {
            let quoted = format!("{text}\"");
            let mut cursor = Cursor { bytes: quoted.as_bytes(), at: 0 };
            assert_eq!(cursor.decimal(), Some(Fx::parse(&text).unwrap()), "{text}");
            assert_eq!(cursor.peek(), Some(b'"'));
        }
    }
}
