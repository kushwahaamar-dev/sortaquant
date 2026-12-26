# ruff: noqa
import gzip, json, sys, collections

f = sys.argv[1]
last = {}  # pair -> (last depth/bbo recv t)
trades = collections.defaultdict(list)
msgs = collections.defaultdict(list)
for line in gzip.open(f, "rt"):
    if '"gap"' in line:
        continue
    i = line.find('"stream":"') + 10
    e = line.find('"', i)
    s = line[i:e]
    sym, _, k = s.partition("@")
    j = line.find('"r":') + 4
    t = int(line[j : line.find(",", j)]) / 1e9
    if k == "trade":
        trades[sym].append(t)
    else:
        msgs[sym].append(t)
import bisect

tot = 0
bad = 0
rows = []
for sym, ts in trades.items():
    m = msgs[sym]
    b = 0
    for t in ts:
        i = bisect.bisect_left(m, t)  # first message at/after trade
        if i >= len(m) or m[i] - t > 1.0:
            b += 1
    rows.append((sym, len(ts), b))
    tot += len(ts)
    bad += b
print("trades", tot, "with no same-pair book message within 1s after:", bad)
print([r for r in rows if r[2]][:20])
