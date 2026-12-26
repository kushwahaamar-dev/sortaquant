//! The simulated exchange and the robot's account. Deterministic: the only clock is the time on the events.

use std::collections::VecDeque;

use crate::book::Book;
use crate::config::{Config, QueueRule};
use crate::error::{Error, Result};
use crate::events::{Event, Level, Side, Ts, Venue, MINUTE, SECOND};
use crate::fixed::{decimal, Fx, SCALE};
use crate::instrument::{Instrument, Instruments};
use crate::reason::Reason;
use crate::result::*;
use crate::strategy::{self, Decision, LeaderPrice, Strategy, View};
use crate::tape;

pub mod snapshot;

/// An order the exchange has accepted. `ahead` is the visible size queued before it.
struct Order {
    px: Fx,
    rem: Fx,
    ahead: Fx,
    /// The size the book last showed at the price, adjusted for trades. Pro rata compares new frames with it.
    seen: Fx,
    /// How much a shrinking book took off `ahead` in the last moments. A trade that follows can be the cause.
    credit: Fx,
    credit_until: Ts,
    active_at: Ts,
    cancel_at: Option<Ts>,
}

/// One side of one pair: the order resting now, and the one that will replace it.
#[derive(Default)]
struct Slot {
    cur: Option<Order>,
    next: Option<Order>,
}

impl Slot {
    /// The price this side will rest at once everything in flight has landed.
    fn intended(&self) -> Option<Fx> {
        match (&self.next, &self.cur) {
            (Some(next), _) => Some(next.px),
            (None, Some(cur)) if cur.cancel_at.is_none() => Some(cur.px),
            _ => None,
        }
    }
}

struct Pending {
    due: Ts,
    fill: usize,
    horizon: usize,
}

#[derive(Default)]
struct MinuteAcc {
    start: Ts,
    bid_us: Ts,
    ask_us: Ts,
    stale_us: Ts,
    orders: u32,
    fills: u32,
    unwinds: u32,
}

struct Pair {
    index: usize,
    strategy: Box<dyn Strategy>,
    queue_rule: QueueRule,
    book: Book,
    leader: Option<LeaderPrice>,
    position: Fx,
    /// Quote currency in units of 1e-16, fees already taken out.
    cash: i128,
    maker_fee: i128,
    taker_fee: i128,
    maker_ppm: i64,
    taker_ppm: i64,
    slots: [Slot; 2],
    /// True while the Binance.US feed is alive and this pair has a book from a depth frame.
    fresh: bool,
    has_depth: bool,
    unwind_due: Option<Ts>,
    last_trade_id: Option<u64>,
    holes: u64,
    /// The best bid and ask of the last book that had both, kept for valuing a position after a lost feed.
    last_touch: Option<(Fx, Fx)>,
    pending: Vec<Pending>,
    last_adv: Ts,
    minute: MinuteAcc,
    maker_fills: u32,
    unwind_fills: u32,
    reason: Reason,
}

fn slot_index(side: Side) -> usize {
    match side {
        Side::Buy => 0,
        Side::Sell => 1,
    }
}

const SIDES: [Side; 2] = [Side::Buy, Side::Sell];

/// A trade and the book message that shows its effect come from the exchange in one burst, but the recorder
/// can write them in either order. On the tape, 99.6 % of the book moves that came before the trade that
/// caused them came within 50 ms of it.
const SAME_BURST: Ts = 100_000;

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum Due {
    Cancel(Side),
    Activate(Side),
    Unwind,
    Markout,
    Stale,
}

/// The account's order limits (Binance.US allows 100 new orders per 10 seconds and 200,000 per day), shared by
/// every pair. Cancels do not count.
#[derive(Default)]
struct OrderBudget {
    last_10s: VecDeque<Ts>,
    last_day: VecDeque<Ts>,
}

impl OrderBudget {
    fn try_spend(&mut self, now: Ts, config: &Config) -> bool {
        while self.last_10s.front().is_some_and(|&t| now - t >= 10 * SECOND) {
            self.last_10s.pop_front();
        }
        while self.last_day.front().is_some_and(|&t| now - t >= DAY) {
            self.last_day.pop_front();
        }
        if self.last_10s.len() >= config.orders_per_10s as usize
            || self.last_day.len() >= config.orders_per_day as usize
        {
            return false;
        }
        self.last_10s.push_back(now);
        self.last_day.push_back(now);
        true
    }
}

struct NewFill {
    side: Side,
    kind: FillKind,
    px: Fx,
    qty: Fx,
    through: bool,
}

impl NewFill {
    fn unwind(side: Side, px: Fx, qty: Fx) -> NewFill {
        NewFill { side, kind: FillKind::Unwind, px, qty, through: false }
    }
}

const DAY: Ts = 24 * 60 * MINUTE;

#[derive(Default)]
struct FeedAcc {
    messages: u64,
    last: Option<Ts>,
    longest: Ts,
    gaps: Vec<GapRow>,
}

impl FeedAcc {
    fn message(&mut self, ts: Ts) {
        self.messages += 1;
        if let Some(last) = self.last {
            self.longest = self.longest.max(ts - last);
        }
        self.last = Some(ts);
    }
}

pub struct Engine {
    instruments: Instruments,
    config: Config,
    code_hash: String,
    pairs: Vec<Option<Pair>>,
    fills: Vec<FillRow>,
    /// The leading mid at the time of each fill, for the leader markout.
    fill_leader_mid: Vec<Option<f64>>,
    minutes: Vec<MinuteRow>,
    feed: [FeedAcc; 2],
    budget: OrderBudget,
    /// The last Binance.US message before the event being handled.
    us_before: Option<Ts>,
    bad_lines: u64,
    start: Option<Ts>,
    now: Ts,
    /// The next whole second the engine's clock will tick at.
    next_tick: Ts,
}

fn round4(x: f64) -> f64 {
    (x * 1e4).round() / 1e4
}

fn fee_of(notional_e16: i128, ppm: i64) -> i128 {
    notional_e16 * i128::from(ppm) / 1_000_000
}

fn bp(sign: i64, from: f64, to: f64) -> Option<f64> {
    (from > 0.0).then(|| round4(sign as f64 * (to - from) / from * 1e4))
}

impl Engine {
    pub fn new(config: Config, code_hash: &str) -> Result<Engine> {
        let make = |pair| strategy::build(&config, pair);
        let strategies = (0..Instruments::embedded().list.len()).map(make).collect::<Result<Vec<_>>>()?;
        Engine::with_strategies(config, code_hash, strategies)
    }

    /// Like `new`, with the given strategy for each pair on the instrument list (one entry per pair, used or not).
    pub fn with_strategies(config: Config, code_hash: &str, strategies: Vec<Box<dyn Strategy>>) -> Result<Engine> {
        config.validate()?;
        let instruments = Instruments::embedded();
        let mut selected = vec![config.pairs.is_empty(); instruments.list.len()];
        for symbol in &config.pairs {
            let index =
                instruments.pair_by_symbol(symbol).ok_or_else(|| Error::Config(format!("unknown pair {symbol}")))?;
            selected[index] = true;
        }
        let mut pairs = Vec::new();
        for ((index, instrument), strategy) in instruments.list.iter().enumerate().zip(strategies) {
            if !selected[index] {
                pairs.push(None);
                continue;
            }
            let (maker_ppm, taker_ppm) = config.fees.rates_ppm(instrument.fee_class);
            pairs.push(Some(Pair {
                index,
                strategy,
                queue_rule: config.queue_rule,
                book: Book::default(),
                leader: None,
                position: Fx::ZERO,
                cash: 0,
                maker_fee: 0,
                taker_fee: 0,
                maker_ppm,
                taker_ppm,
                slots: [Slot::default(), Slot::default()],
                fresh: false,
                has_depth: false,
                unwind_due: None,
                last_trade_id: None,
                holes: 0,
                last_touch: None,
                pending: Vec::new(),
                last_adv: 0,
                minute: MinuteAcc::default(),
                maker_fills: 0,
                unwind_fills: 0,
                reason: Reason::WaitingForBook,
            }));
        }
        Ok(Engine {
            instruments,
            config,
            code_hash: code_hash.to_string(),
            pairs,
            fills: Vec::new(),
            fill_leader_mid: Vec::new(),
            minutes: Vec::new(),
            feed: [FeedAcc::default(), FeedAcc::default()],
            budget: OrderBudget::default(),
            us_before: None,
            bad_lines: 0,
            start: None,
            now: 0,
            next_tick: 0,
        })
    }

    pub fn instruments(&self) -> &Instruments {
        &self.instruments
    }

    pub fn note_bad_line(&mut self) {
        self.bad_lines += 1;
    }

    /// Parses one recorded line and feeds it. Lines the study does not use are dropped.
    pub fn feed_line(&mut self, venue: Venue, line: &str) -> Result<()> {
        match tape::parse_line(venue, line, &self.instruments) {
            Ok(Some(event)) => {
                self.on_event(event);
                Ok(())
            }
            Ok(None) => Ok(()),
            Err(error) => {
                self.bad_lines += 1;
                Err(error)
            }
        }
    }

    pub fn on_event(&mut self, event: Event) {
        let ts = event.ts().max(self.now);
        self.us_before = self.feed[0].last;
        if self.start.is_none() {
            self.start = Some(ts);
            for pair in self.pairs.iter_mut().flatten() {
                pair.last_adv = ts;
                pair.minute.start = ts - ts.rem_euclid(MINUTE);
            }
        }
        self.run_clock(ts);
        if matches!(event, Event::Tick { .. }) {
            return;
        }
        self.now = ts;
        let venue_of = |event: &Event| match event {
            Event::Depth { .. } | Event::Bbo { .. } | Event::Trade { .. } => Some(Venue::Us),
            Event::Leader { .. } => Some(Venue::Com),
            _ => None,
        };
        if let Some(venue) = venue_of(&event) {
            self.feed[feed_index(venue)].message(ts);
        }
        match event {
            Event::Depth { pair, bids, asks, .. } => {
                self.with_pair(pair, ts, |p, _| {
                    p.book.apply_depth(ts, bids, asks);
                    p.has_depth = true;
                    p.observe_book(ts);
                });
                self.decide(pair);
            }
            Event::Bbo { pair, bid, ask, .. } => {
                self.with_pair(pair, ts, |p, _| {
                    p.book.apply_bbo(ts, bid, ask);
                    p.observe_book(ts);
                });
                self.decide(pair);
            }
            Event::Trade { pair, id, px, qty, buyer_is_maker, .. } => {
                self.with_pair(pair, ts, |p, ledger| {
                    p.note_trade_id(id);
                    p.strategy.on_trade(ts, px, qty, buyer_is_maker);
                    p.hit(ts, px, qty, buyer_is_maker, ledger);
                });
                self.decide(pair);
            }
            Event::Leader { leader, bid, ask, .. } => {
                for pair in 0..self.pairs.len() {
                    if self.instruments.leader_of[pair] != Some(leader) {
                        continue;
                    }
                    let Some(p) = self.pairs[pair].as_mut() else { continue };
                    // Most leader messages repeat the price. Nothing a strategy could act on has changed.
                    if let Some(known) = p.leader.as_mut().filter(|l| (l.bid, l.ask) == (bid, ask)) {
                        known.ts = ts;
                        continue;
                    }
                    self.with_pair(pair, ts, |p, _| p.leader = Some(LeaderPrice { bid, ask, ts }));
                    self.decide(pair);
                }
            }
            Event::Gap { venue, reason, .. } => {
                self.feed[feed_index(venue)].gaps.push(GapRow { t_us: ts, reason });
                for pair in 0..self.pairs.len() {
                    self.with_pair(pair, ts, |p, _| match venue {
                        Venue::Us => p.lose_feed(),
                        Venue::Com => p.leader = None,
                    });
                    self.decide(pair);
                }
            }
            Event::Tick { .. } => {}
        }
    }

    /// The engine's own clock: every whole second that has passed gets a tick, so a strategy is asked again even
    /// when the feed is silent. Ticks come from the times on the events alone, so replaying a tape, feeding it
    /// line by line and feeding it in pieces all give the same ticks. `Event::Tick` only moves time forward.
    fn run_clock(&mut self, ts: Ts) {
        if self.next_tick == 0 {
            self.next_tick = (ts / SECOND + 1) * SECOND;
        }
        while self.next_tick <= ts {
            self.now = self.next_tick;
            for pair in 0..self.pairs.len() {
                self.with_pair(pair, self.now, |_, _| ());
                self.decide(pair);
            }
            self.next_tick += SECOND;
        }
    }

    /// Brings one pair up to `ts`, lets `act` change it, and keeps the fills it produced.
    fn with_pair(&mut self, index: usize, ts: Ts, act: impl FnOnce(&mut Pair, &mut Ledger)) {
        let Some(pair) = self.pairs[index].as_mut() else { return };
        let mut ledger = Ledger {
            instruments: &self.instruments,
            fills: &mut self.fills,
            leader_mid: &mut self.fill_leader_mid,
            minutes: &mut self.minutes,
            budget: &mut self.budget,
            config: &self.config,
            us_before: self.us_before,
            us_last: self.feed[0].last,
        };
        pair.advance(ts, &mut ledger);
        act(pair, &mut ledger);
        pair.revive(ts, &ledger);
    }

    fn decide(&mut self, index: usize) {
        let Some(pair) = self.pairs[index].as_mut() else { return };
        pair.decide_for(self.now, &self.instruments.list[index], &self.config, &mut self.budget);
    }

    /// Ends the session and writes the result. Positions still open are valued as if sold into the last book.
    pub fn finish(mut self) -> SessionResult {
        let end = self.now;
        for index in 0..self.pairs.len() {
            self.with_pair(index, end, |_, _| ());
            if let Some(pair) = self.pairs[index].as_mut() {
                let mut ledger = Ledger {
                    instruments: &self.instruments,
                    fills: &mut self.fills,
                    leader_mid: &mut self.fill_leader_mid,
                    minutes: &mut self.minutes,
                    budget: &mut self.budget,
                    config: &self.config,
                    us_before: self.us_before,
                    us_last: self.feed[0].last,
                };
                pair.emit_minute(&mut ledger);
            }
        }
        let mut pairs = Vec::new();
        for pair in self.pairs.iter().flatten() {
            let closing = pair.closing_value();
            pairs.push(PairResult {
                symbol: self.instruments.list[pair.index].symbol.clone(),
                maker_fills: pair.maker_fills,
                unwind_fills: pair.unwind_fills,
                maker_fee_quote: decimal(pair.maker_fee, 16),
                taker_fee_quote: decimal(pair.taker_fee, 16),
                cash_quote: decimal(pair.cash, 16),
                position: pair.position,
                closing_value_quote: decimal(closing, 16),
                net_quote: decimal(pair.cash + closing, 16),
                trade_id_holes: pair.holes,
            });
        }
        let feed = [Venue::Us, Venue::Com]
            .into_iter()
            .zip(self.feed)
            .map(|(venue, acc)| FeedRow {
                venue,
                messages: acc.messages,
                gaps: acc.gaps,
                longest_silence_us: acc.longest,
            })
            .collect();
        SessionResult {
            format: FORMAT.to_string(),
            version: VERSION,
            code_hash: self.code_hash,
            engine_version: env!("CARGO_PKG_VERSION").to_string(),
            config_hash: self.config.hash(),
            config: self.config,
            instruments_fetched: self.instruments.fetched,
            start_us: self.start.unwrap_or(0),
            end_us: end,
            markout_horizons_us: MARKOUT_HORIZONS_US,
            pairs,
            fills: self.fills,
            minutes: self.minutes,
            feed,
            bad_lines: self.bad_lines,
        }
    }
}

fn opposite(side: Side) -> Side {
    match side {
        Side::Buy => Side::Sell,
        Side::Sell => Side::Buy,
    }
}

fn feed_index(venue: Venue) -> usize {
    match venue {
        Venue::Us => 0,
        Venue::Com => 1,
    }
}

/// Where fills and minute rows are written while a pair is being updated.
struct Ledger<'a> {
    instruments: &'a Instruments,
    fills: &'a mut Vec<FillRow>,
    leader_mid: &'a mut Vec<Option<f64>>,
    minutes: &'a mut Vec<MinuteRow>,
    budget: &'a mut OrderBudget,
    config: &'a Config,
    /// When the last Binance.US message of any pair came before the event being handled.
    us_before: Option<Ts>,
    /// When the last Binance.US message of any pair came, this event included.
    us_last: Option<Ts>,
}

impl Pair {
    fn symbol<'a>(&self, ledger: &Ledger<'a>) -> &'a str {
        &ledger.instruments.list[self.index].symbol
    }

    fn note_trade_id(&mut self, id: u64) {
        if let Some(last) = self.last_trade_id {
            if id > last + 1 {
                self.holes += id - last - 1;
            }
        }
        self.last_trade_id = Some(self.last_trade_id.map_or(id, |last| last.max(id)));
    }

    /// A new look at the book. What the book shows at an order's price says how much can still be ahead of it.
    /// Touch ignores it. Strict only cuts the queue down to what is visible, because a drop in size might all
    /// have been behind the order. Pro rata assumes a drop that no trade explains left from everywhere in the
    /// queue alike, so the part ahead shrinks in the same proportion.
    fn observe_book(&mut self, ts: Ts) {
        self.last_touch =
            self.book.best(Side::Buy).zip(self.book.best(Side::Sell)).map(|(b, a)| (b.px, a.px)).or(self.last_touch);
        for side in SIDES {
            let Some(order) = self.slots[slot_index(side)].cur.as_mut() else { continue };
            let Some(visible) = self.book.qty_at(side, order.px) else { continue };
            let before = order.ahead;
            match self.queue_rule {
                QueueRule::Touch => {}
                QueueRule::Strict => order.ahead = order.ahead.min(visible),
                QueueRule::ProRata => {
                    if visible < order.seen {
                        let kept = i128::from(order.ahead.0) * i128::from(visible.0) / i128::from(order.seen.0);
                        order.ahead = Fx(kept as i64);
                    }
                }
            }
            order.seen = visible;
            let taken_off = before - order.ahead;
            if taken_off > Fx::ZERO {
                let kept = if ts <= order.credit_until { order.credit } else { Fx::ZERO };
                order.credit = kept + taken_off;
                order.credit_until = ts + SAME_BURST;
            }
        }
    }

    /// The connection to Binance.US dropped or came back. Nothing can be known about the window in between, so
    /// every order is treated as gone from the moment it was noticed and the book is forgotten.
    fn lose_feed(&mut self) {
        self.fresh = false;
        self.has_depth = false;
        self.slots = [Slot::default(), Slot::default()];
        self.unwind_due = None;
        self.book.forget();
    }

    /// A pair is quoted only while the Binance.US feed as a whole is alive. Pairs that are quiet send nothing for
    /// seconds at a time, so silence on one pair says nothing; silence on all of them does. A pair comes back
    /// once it has a depth frame again and the feed has spoken within the stale limit.
    fn revive(&mut self, ts: Ts, ledger: &Ledger) {
        let alive = ledger.us_last.is_some_and(|last| ts - last <= ledger.config.stale_after_us);
        if !self.fresh && self.has_depth && alive && self.book.mid().is_some() {
            self.fresh = true;
            self.unwind_if_full(ts, ledger.config);
        }
    }

    /// A position within half an order of the cap is sold (or bought) back in full once the order has had time to
    /// arrive. Within half an order counts as full, so rounding in lot sizes cannot leave it just short.
    fn unwind_if_full(&mut self, ts: Ts, config: &Config) {
        let Some(mid) = self.book.mid() else { return };
        let full = i128::from(config.cap_quote.0 - config.order_quote.0 / 2) * i128::from(SCALE);
        if self.position.abs().times(mid) >= full && self.unwind_due.is_none() {
            self.unwind_due = Some(ts + config.latency_us);
        }
    }

    /// Applies what the exchange did on its own between the last call and `ts`, in time order.
    fn advance(&mut self, ts: Ts, ledger: &mut Ledger) {
        while let Some((due_at, due)) = self.next_due(ts, ledger.config.stale_after_us, ledger.us_before) {
            self.roll_to(due_at, ledger);
            match due {
                Due::Cancel(side) => self.slots[slot_index(side)].cur = None,
                Due::Activate(side) => self.activate(side),
                Due::Unwind => {
                    self.unwind_due = None;
                    self.unwind(due_at, ledger);
                    self.decide(due_at, ledger);
                }
                Due::Markout => self.settle_markouts(due_at, ledger),
                Due::Stale => {
                    self.fresh = false;
                    self.decide(due_at, ledger);
                }
            }
        }
        self.roll_to(ts, ledger);
    }

    fn next_due(&self, limit: Ts, stale_after: Ts, us_before: Option<Ts>) -> Option<(Ts, Due)> {
        let mut best: Option<(Ts, Due)> = None;
        let mut offer = |at: Ts, due: Due| {
            if at <= limit && best.is_none_or(|b| (at, due) < b) {
                best = Some((at, due));
            }
        };
        for side in SIDES {
            let slot = &self.slots[slot_index(side)];
            if let Some(at) = slot.cur.as_ref().and_then(|o| o.cancel_at) {
                offer(at, Due::Cancel(side));
            }
            if let Some(order) = &slot.next {
                offer(order.active_at, Due::Activate(side));
            }
        }
        if let Some(at) = self.unwind_due {
            offer(at, Due::Unwind);
        }
        if let Some(at) = self.pending.iter().map(|p| p.due).min() {
            offer(at, Due::Markout);
        }
        if let (true, Some(last)) = (self.fresh, us_before) {
            offer(last + stale_after + 1, Due::Stale);
        }
        best
    }

    /// An order reaches the exchange. Orders are post-only, so one that would trade at once is turned away.
    fn activate(&mut self, side: Side) {
        let slot = &mut self.slots[slot_index(side)];
        let Some(mut order) = slot.next.take() else { return };
        let (own, far) = (self.book.best(side), self.book.best(opposite(side)));
        let crosses = far.is_some_and(|far| match side {
            Side::Buy => order.px >= far.px,
            Side::Sell => order.px <= far.px,
        });
        if crosses {
            return;
        }
        let better_than_best = own.is_some_and(|top| match side {
            Side::Buy => order.px > top.px,
            Side::Sell => order.px < top.px,
        });
        order.seen = if better_than_best { Fx::ZERO } else { self.book.qty_at(side, order.px).unwrap_or(Fx::ZERO) };
        order.ahead = if self.queue_rule == QueueRule::Touch { Fx::ZERO } else { order.seen };
        slot.cur = Some(order);
    }

    /// Adds up time and rolls the one-minute rows forward to `to`.
    fn roll_to(&mut self, to: Ts, ledger: &mut Ledger) {
        loop {
            let end = self.minute.start + MINUTE;
            if to < end {
                break;
            }
            self.accrue(end);
            self.emit_minute(ledger);
            self.minute = MinuteAcc { start: end, ..MinuteAcc::default() };
        }
        self.accrue(to);
    }

    fn accrue(&mut self, to: Ts) {
        let dt = (to - self.last_adv).max(0);
        if self.slots[0].cur.is_some() {
            self.minute.bid_us += dt;
        }
        if self.slots[1].cur.is_some() {
            self.minute.ask_us += dt;
        }
        if !self.fresh {
            self.minute.stale_us += dt;
        }
        self.last_adv = self.last_adv.max(to);
    }

    fn emit_minute(&mut self, ledger: &mut Ledger) {
        let m = &self.minute;
        ledger.minutes.push(MinuteRow {
            pair: self.symbol(ledger).to_string(),
            minute_us: m.start,
            bid_quote_us: m.bid_us,
            ask_quote_us: m.ask_us,
            stale_us: m.stale_us,
            orders_sent: m.orders,
            maker_fills: m.fills,
            unwind_fills: m.unwinds,
            position_end: self.position,
            mid_close: self.book.mid(),
            reason: self.reason,
        });
    }

    /// Asks the strategy what it wants now and moves the resting orders towards it.
    fn decide(&mut self, now: Ts, ledger: &mut Ledger) {
        self.decide_for(now, &ledger.instruments.list[self.index], ledger.config, ledger.budget);
    }

    fn decide_for(&mut self, now: Ts, instrument: &Instrument, config: &Config, budget: &mut OrderBudget) {
        let view = View {
            now,
            instrument,
            book: &self.book,
            leader: self.leader,
            position: self.position,
            bid_quote: self.slots[0].intended(),
            ask_quote: self.slots[1].intended(),
            feed_fresh: self.fresh,
            unwinding: self.unwind_due.is_some(),
            config,
        };
        let decision = self.strategy.decide(&view);
        self.reason = decision.reason;
        self.place(decision, now, config, budget);
    }

    /// Moves the resting orders towards what the strategy asked for.
    /// The old order is cancelled at once, but a new one goes out only if the account's order limits allow it. If
    /// they do not, the next decision asks again.
    fn place(&mut self, decision: Decision, now: Ts, config: &Config, budget: &mut OrderBudget) {
        let latency = config.latency_us;
        for (side, want) in [(Side::Buy, decision.bid), (Side::Sell, decision.ask)] {
            let slot = &mut self.slots[slot_index(side)];
            if want.map(|q| q.px) == slot.intended() {
                continue;
            }
            slot.next = None;
            if let Some(cur) = slot.cur.as_mut() {
                cur.cancel_at.get_or_insert(now + latency);
            }
            if let Some(quote) = want {
                if !budget.try_spend(now, config) {
                    continue;
                }
                slot.next = Some(Order {
                    px: quote.px,
                    rem: quote.qty,
                    ahead: Fx::ZERO,
                    seen: Fx::ZERO,
                    credit: Fx::ZERO,
                    credit_until: 0,
                    active_at: now + latency,
                    cancel_at: None,
                });
                self.minute.orders += 1;
            }
        }
    }

    /// A trade printed. Strict rule: only trades move an order up its queue.
    fn hit(&mut self, ts: Ts, px: Fx, qty: Fx, buyer_is_maker: bool, ledger: &mut Ledger) {
        // The aggressor sold into the bids when the buyer was the resting side.
        let side = if buyer_is_maker { Side::Buy } else { Side::Sell };
        let Some(order) = self.slots[slot_index(side)].cur.as_mut() else { return };
        let through = match side {
            Side::Buy => px < order.px,
            Side::Sell => px > order.px,
        };
        let at = px == order.px;
        if !through && !at {
            return;
        }
        let mut available = qty;
        if at {
            // The book message that shows this trade's effect often arrives just before the trade message. The
            // queue has already been cut for it, so that part of the trade must not cut it again.
            let explained = if ts <= order.credit_until { order.credit.min(qty) } else { Fx::ZERO };
            order.credit = order.credit - explained;
            let counted = qty - explained;
            let used = counted.min(order.ahead);
            order.ahead = order.ahead - used;
            order.seen = order.seen - counted.min(order.seen);
            available = counted - used;
        } else {
            // Everything that was ahead of the order has traded, or the price would not have got this far.
            order.ahead = Fx::ZERO;
            order.seen = Fx::ZERO;
        }
        let filled = available.min(order.rem);
        if filled <= Fx::ZERO {
            return;
        }
        order.rem = order.rem - filled;
        let fill_px = order.px;
        if order.rem == Fx::ZERO {
            self.slots[slot_index(side)].cur = None;
        }
        self.record_fill(ts, NewFill { side, kind: FillKind::Maker, px: fill_px, qty: filled, through }, ledger);
        self.unwind_if_full(ts, ledger.config);
    }

    fn record_fill(&mut self, ts: Ts, fill: NewFill, ledger: &mut Ledger) {
        let NewFill { side, kind, px, qty, through } = fill;
        let notional = px.times(qty);
        let (ppm, fee_total) = match kind {
            FillKind::Maker => (self.maker_ppm, &mut self.maker_fee),
            FillKind::Unwind => (self.taker_ppm, &mut self.taker_fee),
        };
        let fee = fee_of(notional, ppm);
        *fee_total += fee;
        self.cash -= i128::from(side.sign()) * notional + fee;
        self.position = Fx(self.position.0 + side.sign() * qty.0);
        match kind {
            FillKind::Maker => {
                self.maker_fills += 1;
                self.minute.fills += 1;
            }
            FillKind::Unwind => {
                self.unwind_fills += 1;
                self.minute.unwinds += 1;
            }
        }
        let index = ledger.fills.len();
        ledger.fills.push(FillRow {
            pair: self.symbol(ledger).to_string(),
            t_us: ts,
            side,
            kind,
            price: px,
            qty,
            through,
            fee_quote: decimal(fee, 16),
            position_after: self.position,
            markout_own_bp: [None; 5],
            markout_leader_bp: [None; 5],
        });
        ledger.leader_mid.push(self.leader.map(|l| (l.bid.to_f64() + l.ask.to_f64()) / 2.0));
        for (horizon, after) in MARKOUT_HORIZONS_US.iter().enumerate() {
            self.pending.push(Pending { due: ts + after, fill: index, horizon });
        }
    }

    fn settle_markouts(&mut self, at: Ts, ledger: &mut Ledger) {
        let own_mid = self.book.mid().map(Fx::to_f64);
        let leader_mid = self.leader.map(|l| (l.bid.to_f64() + l.ask.to_f64()) / 2.0);
        let (due, rest): (Vec<Pending>, Vec<Pending>) = self.pending.drain(..).partition(|p| p.due <= at);
        self.pending = rest;
        for pending in due {
            let row = &mut ledger.fills[pending.fill];
            let sign = row.side.sign();
            row.markout_own_bp[pending.horizon] = own_mid.and_then(|mid| bp(sign, row.price.to_f64(), mid));
            let leader_then = ledger.leader_mid[pending.fill];
            row.markout_leader_bp[pending.horizon] =
                leader_then.zip(leader_mid).and_then(|(then, now)| bp(sign, then, now));
        }
    }

    /// Sells or buys back the whole position against the visible book, level by level.
    fn unwind(&mut self, ts: Ts, ledger: &mut Ledger) {
        let instrument = &ledger.instruments.list[self.index];
        let qty = self.position.abs().round_down_to(instrument.lot);
        let notional_floor = instrument.min_notional.times(Fx(SCALE));
        let (side, hit_side) = if self.position > Fx::ZERO { (Side::Sell, Side::Buy) } else { (Side::Buy, Side::Sell) };
        let levels = self.book.levels(hit_side);
        let Some(last) = levels.last().copied() else { return };
        if qty < instrument.min_qty || qty.times(last.px) < notional_floor {
            return;
        }
        let mut left = qty;
        for level in levels {
            let take = left.min(level.qty);
            if take > Fx::ZERO {
                self.record_fill(ts, NewFill::unwind(side, level.px, take), ledger);
                left = left - take;
            }
        }
        if left > Fx::ZERO {
            self.record_fill(ts, NewFill::unwind(side, last.px, left), ledger);
        }
    }

    /// What the open position would bring in if sold into the visible book now, after the taker fee.
    fn closing_value(&self) -> i128 {
        let (hit_side, sign) = if self.position > Fx::ZERO { (Side::Buy, 1) } else { (Side::Sell, -1) };
        let levels: Vec<Level> = self.book.levels(hit_side);
        if levels.is_empty() {
            // The book was forgotten after a lost feed: value the position at the far side of the last book
            // that was seen, as a taker order would have got it.
            let far = self.last_touch.map(|(bid, ask)| if sign > 0 { bid } else { ask });
            let notional = far.map_or(0, |px| self.position.abs().times(px));
            return i128::from(sign) * notional - fee_of(notional, self.taker_ppm);
        }
        let mut left = self.position.abs();
        let mut notional = 0i128;
        for level in &levels {
            let take = left.min(level.qty);
            notional += level.px.times(take);
            left = left - take;
        }
        if let Some(last) = levels.last() {
            notional += last.px.times(left);
        }
        let fee = fee_of(notional, self.taker_ppm);
        i128::from(sign) * notional - fee
    }
}
