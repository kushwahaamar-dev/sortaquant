# ruff: noqa
import json, sys

sys.path.insert(0, ".")
import mysim

pair = sys.argv[1]
rule = sys.argv[2]
e = json.load(open(sys.argv[3]))
s = mysim.Sim(pair, rule=rule)
s.run(open("us.jsonl"), pair)
P = pair.upper()
ep = [p for p in e["pairs"] if p["symbol"] == P][0]
print(
    "engine pos",
    ep["position"],
    "closing",
    ep["closing_value_quote"],
    "cash",
    ep["cash_quote"],
    "fees",
    ep["maker_fee_quote"],
    ep["taker_fee_quote"],
)
print("mine pos", s.pos / 1e8, "closing", s.closing() / 1e8, "cash", s.cash / 1e8, "fees", s.fees / 1e8)
E_ = [
    (f["t_us"] * 1000, f["side"], float(f["price"]), float(f["qty"]), f["kind"])
    for f in e["fills"]
    if f["pair"] == P
]
M_ = [
    (f[0], "buy" if f[1] == "B" else "sell", f[2] / 1e8, f[3] / 1e8, "maker" if f[4] == "M" else "unwind")
    for f in s.fills
]
print(len(E_), len(M_))
for a, b in zip(E_, M_):
    if (a[0], a[1], round(a[2], 8), round(a[3], 6), a[4]) != (
        b[0],
        b[1],
        round(b[2], 8),
        round(b[3], 6),
        b[4],
    ):
        print("first diff", a, b)
        break
