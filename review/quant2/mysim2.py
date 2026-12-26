"""Independent plain-maker simulation, written from the brief. Several pairs share one order budget.
Integers scaled by 1e8; times in ns. Per pair: book from bookTicker over depth20, one resting order per side,
strict queue (ahead only falls through trades or when the visible size at the price is smaller), orders reach
the exchange after L, unwinds as a market order after L walking the visible book, taker fee 2 bp."""
import collections

S = 10**8
SEC = 10**9


def P(s):
    a, _, b = s.partition('.')
    return int(a) * S + int((b + '00000000')[:8])


class Order:
    __slots__ = ('px', 'rem', 'ahead', 'act', 'cancel')

    def __init__(s, px, rem, act):
        s.px, s.rem, s.ahead, s.act, s.cancel = px, rem, 0, act, None


class Budget:
    def __init__(s, per10=100, perday=200000):
        s.q10 = collections.deque(); qd = collections.deque(); s.qd = qd; s.per10 = per10; s.perday = perday
        s.refused = 0; s.spent = 0

    def spend(s, now):
        while s.q10 and now - s.q10[0] >= 10 * SEC: s.q10.popleft()
        while s.qd and now - s.qd[0] >= 86400 * SEC: s.qd.popleft()
        if len(s.q10) >= s.per10 or len(s.qd) >= s.perday:
            s.refused += 1; return False
        s.q10.append(now); s.qd.append(now); s.spent += 1
        return True


class Pair:
    def __init__(s, sym, inst, events, budget, L=100_000_000, order_usd=50, cap_usd=100, rule='strict',
                 lookahead=True, fee_ppm=200, stale_ns=2 * SEC):
        s.sym = sym; s.events = events; s.budget = budget; s.L = L; s.rule = rule; s.lookahead = lookahead
        s.lot, s.minq, s.minnot = P(inst['lot']), P(inst['min_qty']), P(inst['min_notional'])
        s.ordq = order_usd * S; s.cap = cap_usd * S; s.fee_ppm = fee_ppm
        s.bids = s.asks = None; s.dep_t = -1; s.bbo = None; s.bbo_t = -1
        s.cur = {'B': None, 'S': None}; s.nxt = {'B': None, 'S': None}
        s.pos = 0; s.cash = 0; s.fills = []; s.unwind_at = None; s.live = False
        s.i = 0; s.log = None; s.leader = None

    # ---- book
    def fresh_bbo(s): return s.bbo is not None and s.bbo_t >= s.dep_t

    def best(s, sd):
        if s.fresh_bbo(): return (s.bbo[0], s.bbo[1]) if sd == 'B' else (s.bbo[2], s.bbo[3])
        if s.bids is None: return None
        lv = s.bids if sd == 'B' else s.asks
        return lv[0] if lv else None

    def levels(s, sd):
        if s.bids is None: return []
        d = s.bids if sd == 'B' else s.asks
        if s.fresh_bbo():
            top = (s.bbo[0], s.bbo[1]) if sd == 'B' else (s.bbo[2], s.bbo[3])
            return [top] + [l for l in d if (l[0] < top[0] if sd == 'B' else l[0] > top[0])]
        return list(d)

    def qty_at(s, sd, px):
        lv = s.levels(sd)
        for l in lv:
            if l[0] == px: return l[1]
        if not lv: return None
        w = lv[-1][0]
        return 0 if (px > w if sd == 'B' else px < w) else None

    def mid(s):
        b, a = s.best('B'), s.best('S')
        return None if b is None or a is None else (b[0] + a[0]) // 2

    # ---- money
    def book_fill(s, sd, px, qty, ts, kind, through=None):
        notional = px * qty
        fee = notional * (s.fee_ppm if kind == 'unwind' else 0) // 1_000_000
        sg = 1 if sd == 'B' else -1
        s.cash -= sg * notional + fee
        s.pos += sg * qty
        s.fills.append((ts, sd, px, qty, kind, through))

    def qty_for(s, px):
        q = s.ordq * S // px
        q -= q % s.lot
        return None if q < s.minq or q * px < s.minnot * S else q

    # ---- strategy
    def decide(s, now):
        want = {'B': None, 'S': None}
        if s.unwind_at is None and s.live:
            bb, aa = s.best('B'), s.best('S')
            if bb and aa:
                qb, qa = s.qty_for(bb[0]), s.qty_for(aa[0])
                if qb is not None and qa is not None:
                    if (s.pos + qb) * bb[0] <= s.cap * S: want['B'] = (bb[0], qb)
                    if (-s.pos + qa) * aa[0] <= s.cap * S: want['S'] = (aa[0], qa)
        for sd in 'BS':
            w = want[sd]; n = s.nxt[sd]; c = s.cur[sd]
            intended = n.px if n else (c.px if c and c.cancel is None else None)
            if (w[0] if w else None) == intended: continue
            s.nxt[sd] = None
            if c is not None and c.cancel is None: c.cancel = now + s.L
            if w and s.budget.spend(now):
                s.nxt[sd] = Order(w[0], w[1], now + s.L)

    def activate(s, sd, ts):
        o = s.nxt[sd]; s.nxt[sd] = None
        if o is None: return
        far = s.best('S' if sd == 'B' else 'B')
        if far and ((sd == 'B' and o.px >= far[0]) or (sd == 'S' and o.px <= far[0])): return
        top = s.best(sd)
        better = top and ((sd == 'B' and o.px > top[0]) or (sd == 'S' and o.px < top[0]))
        vis = 0 if better else (s.qty_at(sd, o.px) or 0)
        o.ahead = 0 if s.rule == 'touch' else vis
        s.cur[sd] = o
        if s.log is not None: s.log.append((ts, 'act', sd, o.px, o.ahead))

    def do_unwind(s, ts):
        s.unwind_at = None
        if s.pos == 0: return
        q = abs(s.pos); q -= q % s.lot
        hit = 'B' if s.pos > 0 else 'S'; side = 'S' if s.pos > 0 else 'B'
        lv = s.levels(hit)
        if not lv or q < s.minq or q * lv[-1][0] < s.minnot * S: return
        left = q
        for p_, q_ in lv:
            take = min(left, q_)
            if take > 0: s.book_fill(side, p_, take, ts, 'unwind'); left -= take
        if left > 0: s.book_fill(side, lv[-1][0], left, ts, 'unwind')

    def timers(s, upto):
        while True:
            c = []
            for sd in 'BS':
                if s.cur[sd] and s.cur[sd].cancel is not None: c.append((s.cur[sd].cancel, 0, sd))
                if s.nxt[sd]: c.append((s.nxt[sd].act, 1, sd))
            if s.unwind_at is not None: c.append((s.unwind_at, 2, ''))
            c = [x for x in c if x[0] <= upto]
            if not c: return
            t, k, sd = min(c)
            if k == 0: s.cur[sd] = None
            elif k == 1: s.activate(sd, t)
            else: s.do_unwind(t); s.decide(t)

    def check_full(s, ts):
        m = s.mid()
        if m and abs(s.pos) * m >= (s.cap - s.ordq // 2) * S and s.unwind_at is None:
            s.unwind_at = ts + s.L

    def explained(s, sd, px, drop):
        if not s.lookahead or drop <= 0: return 0
        tot = 0; t0 = s.events[s.i][0]
        for j in range(s.i + 1, len(s.events)):
            r2, k2, x2 = s.events[j]
            if r2 - t0 > 100_000_000: break
            if k2 == 't' and (x2[3] == (sd == 'B')) and P(x2[1]) == px: tot += P(x2[2])
        return min(drop, tot)

    def observe(s):
        for sd in 'BS':
            o = s.cur[sd]
            if o is None: continue
            vis = s.qty_at(sd, o.px)
            if vis is None or s.rule != 'strict': continue
            new = min(o.ahead, vis + s.explained(sd, o.px, o.ahead - vis))
            if s.log is not None and new != o.ahead: s.log.append((s.events[s.i][0], 'cap', sd, o.px, o.ahead, new, vis))
            o.ahead = new

    def on_event(s, ts):
        r, k, x = s.events[s.i]
        s.timers(ts)
        if k == 'd':
            s.bids = [(P(p), P(q)) for p, q in x[0]]; s.asks = [(P(p), P(q)) for p, q in x[1]]
            s.dep_t = ts; s.observe()
        elif k == 'b':
            s.bbo = (P(x[0]), P(x[1]), P(x[2]), P(x[3])); s.bbo_t = ts; s.observe()
        elif k == 'l':
            if x == s.leader: return
            s.leader = x
        else:
            px, qty = P(x[1]), P(x[2]); sd = 'B' if x[3] else 'S'
            o = s.cur[sd]
            if o is not None:
                through = px < o.px if sd == 'B' else px > o.px
                at = px == o.px
                if through or at:
                    avail = qty
                    if at:
                        used = min(qty, o.ahead); o.ahead -= used; avail = qty - used
                    else:
                        o.ahead = 0
                    f = min(avail, o.rem)
                    if f > 0:
                        o.rem -= f
                        if o.rem == 0: s.cur[sd] = None
                        s.book_fill(sd, o.px, f, ts, 'maker', through)
                        if s.log is not None: s.log.append((ts, 'fill', sd, o.px, f, o.ahead))
                        s.check_full(ts)
        if not s.live and s.bids is not None: s.live = True
        s.decide(ts)

    def closing(s):
        if s.pos == 0: return 0
        hit = 'B' if s.pos > 0 else 'S'; lv = s.levels(hit)
        left = abs(s.pos); n = 0
        for p_, q_ in lv:
            t_ = min(left, q_); n += p_ * t_; left -= t_
        n += lv[-1][0] * left
        return (1 if s.pos > 0 else -1) * n - n * s.fee_ppm // 1_000_000


def run(pairs, ticks=True, per10=100, **kw):
    """pairs: dict sym -> (inst, events). Returns dict sym -> Pair, and the budget."""
    budget = Budget(per10=per10)
    ps = {sym: Pair(sym, inst, ev, budget, **kw) for sym, (inst, ev) in pairs.items()}
    order = list(ps)
    heads = [(ev[0][0], n, sym) for n, (sym, (inst, ev)) in enumerate(pairs.items()) if ev]
    import heapq
    heapq.heapify(heads)
    next_tick = None
    now = 0
    while heads:
        r, n, sym = heapq.heappop(heads)
        p = ps[sym]
        # the engine's clock: a decision on every whole second that has passed, for every pair
        if ticks:
            if next_tick is None: next_tick = (r // SEC + 1) * SEC
            while next_tick <= r:
                for q in order:
                    ps[q].timers(next_tick); ps[q].decide(next_tick)
                next_tick += SEC
        p.on_event(r)
        p.i += 1
        if p.i < len(p.events): heapq.heappush(heads, (p.events[p.i][0], n, sym))
    return ps, budget
