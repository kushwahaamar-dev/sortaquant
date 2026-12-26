# ruff: noqa
import json, sys, glob
from sortaquant import replay_files

h = sys.argv[1]
cfg = sys.argv[2]
us = sorted(glob.glob(f"../../tape/binance_us/20261225/{h}-*.gz"))
com = sorted(glob.glob(f"../../tape/binance_com/20261225/{h}-*.gz"))
r = json.loads(replay_files(cfg, "x", us, com))
json.dump(r, open(sys.argv[3], "w"))
mins = {}
for m in r["minutes"]:
    mins[m["minute_us"]] = mins.get(m["minute_us"], 0) + m["orders_sent"]
v = sorted(mins.values())
print(
    "minutes",
    len(v),
    "orders/min mean",
    sum(v) / len(v),
    "max",
    v[-1],
    "total",
    sum(v),
    "per sec",
    sum(v) / (len(v) * 60),
)
print("maker fills", sum(p["maker_fills"] for p in r["pairs"]))
