# ruff: noqa
"""Independent plain market maker replay, written from the brief only (not from the engine code).
Prices and sizes are integers at 1e-8. Times are receive-time nanoseconds.
Usage, from a folder holding us.jsonl (recorder lines of one or more Binance.US pairs):
  python mysim.py PAIR strict|touch CAP_VISIBLE(0|1) LATENCY_MS
The pairs it knows (lot, tick) are listed in PAIRS. extract.py cuts us.jsonl out of the tape."""

import json, sys, bisect

S = 10**8


def p8(s):
    a, _, b = s.partition(".")
    return int(a) * S + int((b + "00000000")[:8])


PAIRS = {
    "ethusd": dict(lot=10**4, minq=10**4, tick=10**6),
    "adausd": dict(lot=10**7, minq=10**7, tick=10**3),
    "solusd": dict(lot=10**5, minq=10**5, tick=10**6),
    "btcusd": dict(lot=1000, minq=1000, tick=10**6),  # lot 0.00001
    "xrpusd": dict(lot=10**7, minq=10**7, tick=10**4),
}  # lot 0.1, tick 0.0001


class Book:
    def __init__(self):
        self.bids = {}
        self.asks = {}

    def depth(self, bids, asks):
        self.bids = {p8(p): p8(q) for p, q in bids}
        self.asks = {p8(p): p8(q) for p, q in asks}

    def ticker(self, b, bq, a, aq):
        self.bids = {p: q for p, q in self.bids.items() if p <= b}
        self.bids[b] = bq
        self.asks = {p: q for p, q in self.asks.items() if p >= a}
        self.asks[a] = aq

    def best(self, side):
        if side == "B":
            return max(self.bids) if self.bids else None
        return min(self.asks) if self.asks else None

    def qty(self, side, px):
        d = self.bids if side == "B" else self.asks
        if px in d:
            return d[px]
        return 0

    def levels(self, side):  # best first
        if side == "B":
            return sorted(self.bids.items(), reverse=True)
        return sorted(self.asks.items())


class Order:
    def __init__(s, px, qty, active_at):
        s.px = px
        s.rem = qty
        s.qty = qty
        s.active_at = active_at
        s.ahead = 0
        s.cancel_at = None


class Sim:
    def __init__(
        self,
        pair,
        latency=100_000_000,
        rule="strict",
        cap_visible=False,
        order_q=50 * S,
        cap_q=100 * S,
        taker_ppm=200,
        unwind_frac=0.75,
    ):
        self.c = PAIRS[pair]
        self.L = latency
        self.rule = rule
        self.capv = cap_visible
        self.oq = order_q
        self.capq = cap_q
        self.taker = taker_ppm
        self.unf = unwind_frac
        self.book = Book()
        self.cur = {"B": None, "S": None}
        self.nxt = {"B": None, "S": None}
        self.pos = 0
        self.cash = 0
        self.maker_notional = 0
        self.unw_notional = 0
        self.fees = 0
        self.unwind_at = None
        self.fills = []
        self.have_depth = False

    # ---- helpers
    def q_for(self, px):
        raw = self.oq * S // px
        q = raw // self.c["lot"] * self.c["lot"]
        if q < self.c["minq"] or q * px // S < S:
            return None
        return q

    def mid(self):
        b, a = self.book.best("B"), self.book.best("S")
        return None if b is None or a is None else (b + a) / 2

    def intended(self, side):
        n = self.nxt[side]
        if n:
            return n.px
        c = self.cur[side]
        if c and c.cancel_at is None:
            return c.px
        return None

    # ---- time-driven things
    def due(self, t):
        while True:
            cands = []
            for sd in "BS":
                c = self.cur[sd]
                if c and c.cancel_at is not None and c.cancel_at <= t:
                    cands.append((c.cancel_at, 0, sd))
                n = self.nxt[sd]
                if n and n.active_at <= t:
                    cands.append((n.active_at, 1, sd))
            if self.unwind_at is not None and self.unwind_at <= t:
                cands.append((self.unwind_at, 2, None))
            if not cands:
                return
            at, kind, sd = min(cands)
            if kind == 0:
                self.cur[sd] = None
            elif kind == 1:
                self.activate(sd)
            else:
                self.unwind_at = None
                self.unwind(at)
                self.decide(at)

    def activate(self, sd):
        o = self.nxt[sd]
        self.nxt[sd] = None
        far = self.book.best("S" if sd == "B" else "B")
        if far is not None and ((sd == "B" and o.px >= far) or (sd == "S" and o.px <= far)):
            return  # post-only reject
        own = self.book.best(sd)
        better = own is not None and ((sd == "B" and o.px > own) or (sd == "S" and o.px < own))
        vis = 0 if better else self.book.qty(sd, o.px)
        o.ahead = 0 if self.rule == "touch" else vis
        self.cur[sd] = o

    # ---- strategy
    def decide(self, t):
        if self.unwind_at is not None:
            want = {"B": None, "S": None}
        elif not self.have_depth:
            return
        else:
            want = {}
            b, a = self.book.best("B"), self.book.best("S")
            if b is None or a is None:
                return
            bq, aq = self.q_for(b), self.q_for(a)
            if bq is None or aq is None:
                want = {"B": None, "S": None}
            else:
                cap = self.capq
                want["B"] = (b, bq) if (self.pos + bq) * b // S <= cap else None
                want["S"] = (a, aq) if (-self.pos + aq) * a // S <= cap else None
        for sd in "BS":
            w = want[sd]
            if (w[0] if w else None) == self.intended(sd):
                continue
            self.nxt[sd] = None
            c = self.cur[sd]
            if c and c.cancel_at is None:
                c.cancel_at = t + self.L
            if w:
                self.nxt[sd] = Order(w[0], w[1], t + self.L)

    def cap_ahead(self):
        for sd in "BS":
            o = self.cur[sd]
            if o and self.rule != "touch":
                vis = self.book.qty(sd, o.px)
                if vis < o.ahead:
                    o.ahead = vis

    # ---- fills
    def trade(self, t, px, q, buyer_is_maker):
        sd = "B" if buyer_is_maker else "S"
        o = self.cur[sd]
        if not o:
            return
        through = px < o.px if sd == "B" else px > o.px
        if not through and px != o.px:
            return
        if through:
            o.ahead = 0
            avail = q
        else:
            used = min(q, o.ahead)
            o.ahead -= used
            avail = q - used
        f = min(avail, o.rem)
        if f <= 0:
            return
        o.rem -= f
        if o.rem == 0:
            self.cur[sd] = None
        self.record(t, sd, o.px, f, "M")
        mid = self.mid() or o.px
        if abs(self.pos) * mid / S >= self.capq - self.oq / 2 and self.unwind_at is None:
            self.unwind_at = t + self.L

    def record(self, t, sd, px, q, kind):
        sg = 1 if sd == "B" else -1
        notional = px * q // S
        fee = notional * (self.taker if kind == "U" else 0) // 1_000_000
        self.cash -= sg * notional + fee
        self.fees += fee
        self.pos += sg * q
        if kind == "M":
            self.maker_notional += notional
        else:
            self.unw_notional += notional
        self.fills.append((t, sd, px, q, kind))

    def unwind(self, t):
        if self.pos == 0:
            return
        q = abs(self.pos) // self.c["lot"] * self.c["lot"]
        hit = "B" if self.pos > 0 else "S"
        sd = "S" if self.pos > 0 else "B"
        lv = self.book.levels(hit)
        if not lv or q < self.c["minq"] or q * lv[-1][0] // S < S:
            return
        left = q
        for px, lq in lv:
            take = min(left, lq)
            if take > 0:
                self.record(t, sd, px, take, "U")
                left -= take
        if left > 0:
            self.record(t, sd, lv[-1][0], left, "U")

    def closing(self):
        if self.pos == 0:
            return 0
        hit = "B" if self.pos > 0 else "S"
        lv = self.book.levels(hit)
        left = abs(self.pos)
        n = 0
        for px, lq in lv:
            take = min(left, lq)
            n += px * take // S
            left -= take
        if lv:
            n += lv[-1][0] * left // S
        fee = n * self.taker // 1_000_000
        return (1 if self.pos > 0 else -1) * n - fee

    # ---- feed
    def run(self, lines, pair):
        key = pair
        last_t = 0
        for line in lines:
            if '"gap"' in line:
                raise SystemExit("gap in input")
            i = line.find('"r":') + 4
            j = line.find(",", i)
            t = int(line[i:j]) // 1000 * 1000
            k = line.find('"stream":"') + 10
            e = line.find('"', k)
            stream = line[k:e]
            sym, _, kind = stream.partition("@")
            if sym != key:
                continue
            m = json.loads(line)["m"]["data"]
            self.due(t)  # times in ns already
            if kind.startswith("depth"):
                self.book.depth(m["bids"], m["asks"])
                self.have_depth = True
            elif kind == "bookTicker":
                if not self.have_depth:
                    continue
                self.book.ticker(p8(m["b"]), p8(m["B"]), p8(m["a"]), p8(m["A"]))
            elif kind == "trade":
                self.trade(t, p8(m["p"]), p8(m["q"]), m["m"])
            if self.capv and kind != "trade":
                self.cap_ahead()
            self.decide(t)
            last_t = t
        self.due(last_t)

    def result(self):
        net = self.cash + self.closing()
        return dict(
            fills=sum(1 for f in self.fills if f[4] == "M"),
            unwinds=sum(1 for f in self.fills if f[4] == "U"),
            maker_notional=self.maker_notional / S,
            unw_notional=self.unw_notional / S,
            fees=self.fees / S,
            net=net / S,
            bp=net / self.maker_notional * 1e4 if self.maker_notional else None,
            pos=self.pos / S,
        )


if __name__ == "__main__":
    pair = sys.argv[1]
    rule = sys.argv[2]
    capv = sys.argv[3] == "1"
    L = int(sys.argv[4]) * 1_000_000
    lines = open("us.jsonl")
    s = Sim(pair, latency=L, rule=rule, cap_visible=capv)
    s.run(lines, pair)
    print(json.dumps(s.result()))
    json.dump(s.fills, open(f"my_fills_{pair}_{rule}_{sys.argv[4]}.json", "w"))
