# ruff: noqa
import json, sys
from sortaquant import replay_lines

cfg = json.loads(sys.argv[1])
out = sys.argv[2]
cfg.setdefault("pairs", ["BTCUSD", "XRPUSD"])
us = open("us.jsonl").read().splitlines()
com = open("com.jsonl").read().splitlines() if cfg.pop("_com", False) else []
r = json.loads(replay_lines(json.dumps(cfg), "x", us, com))
json.dump(r, open(out, "w"))
for p in r["pairs"]:
    print(
        p["symbol"],
        p["maker_fills"],
        p["unwind_fills"],
        p["net_quote"],
        p["position"],
        p["closing_value_quote"],
    )
