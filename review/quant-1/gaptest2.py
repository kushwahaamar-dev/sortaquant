# ruff: noqa
import json
from sortaquant import replay_lines

e = json.load(open("e_strict.json"))
un = [f for f in e["fills"] if f["pair"] == "BTCUSD" and f["kind"] != "maker"]
t_unw = un[5]["t_us"]  # 6th unwind
t_gap = t_unw - 50_000  # 50 ms before it executes, i.e. 50 ms after the fill that triggered it
us = open("us.jsonl").read().splitlines()
out = []
done = False
for l in us:
    r = int(l[5 : l.index(",")]) // 1000
    if not done and r >= t_gap:
        out.append('{"r":%d,"gap":"test"}' % (t_gap * 1000))
        done = True
    out.append(l)
res = json.loads(replay_lines(json.dumps({"pairs": ["BTCUSD"]}), "x", out, []))
fl = [f for f in res["fills"] if f["pair"] == "BTCUSD"]
after = [f for f in fl if f["t_us"] > t_gap]
print(
    "gap at",
    t_gap,
    "position before gap (last fill before):",
    [f["position_after"] for f in fl if f["t_us"] <= t_gap][-1],
)
for f in after[:8]:
    print(
        round((f["t_us"] - t_gap) / 1e6, 3),
        "s",
        f["kind"],
        f["side"],
        f["qty"],
        "pos after",
        f["position_after"],
    )
