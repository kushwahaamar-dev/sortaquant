# ruff: noqa
import json
from sortaquant import replay_lines

us = open("us.jsonl").read().splitlines()
# insert a US gap every 5 minutes (a reconnect: gap line, then 0.5 s of nothing)
out = []
nxt = None
for l in us:
    r = int(l[5 : l.index(",")])
    if nxt is None:
        nxt = r + 300 * 10**9
    if r >= nxt:
        out.append('{"r":%d,"gap":"test reconnect"}' % r)
        nxt += 300 * 10**9
    out.append(l)
for name, lines in (("nogap", us), ("gaps", out)):
    res = json.loads(replay_lines(json.dumps({"pairs": ["BTCUSD", "XRPUSD"]}), "x", lines, []))
    for sym, px in (("BTCUSD", 50000), ("XRPUSD", 0.83)):
        fl = [f for f in res["fills"] if f["pair"] == sym]
        mx = max(abs(float(f["position_after"])) * float(f["price"]) for f in fl)
        # time over cap
        print(
            name,
            sym,
            "maker fills",
            sum(1 for f in fl if f["kind"] == "maker"),
            "unwinds",
            sum(1 for f in fl if f["kind"] != "maker"),
            "max |pos| $",
            round(mx, 1),
            "net",
            [p["net_quote"] for p in res["pairs"] if p["symbol"] == sym][0],
        )
