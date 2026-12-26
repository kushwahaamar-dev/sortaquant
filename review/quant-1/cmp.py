# ruff: noqa
import json, sys

pair = sys.argv[1].upper()
rule = sys.argv[3] if len(sys.argv) > 3 else "strict"
e = json.load(open(sys.argv[2]))
ef = [f for f in e["fills"] if f["pair"] == pair and f["kind"] == "maker"]
mf = [f for f in json.load(open(f"my_fills_{pair.lower()}_{rule}_100.json")) if f[4] == "M"]
print(e["fills"][0].keys() if e["fills"] else None)
E = [
    (
        f["t_us"] * 1000,
        "B" if f["side"] == "buy" else "S",
        round(float(f["price"]) * 1e8),
        round(float(f["qty"]) * 1e8),
    )
    for f in ef
]
M = [(f[0], f[1], f[2], f[3]) for f in mf]
print(len(E), len(M))
es = set(E)
ms = set(M)
print("common", len(es & ms), "engine only", len(es - ms), "mine only", len(ms - es))
# match by (time,side,px) ignoring qty
ek = {(a, b, c) for a, b, c, d in E}
mk = {(a, b, c) for a, b, c, d in M}
print("common key", len(ek & mk))
for name, s, o in (("engine only", es - ms, ms), ("mine only", ms - es, es)):
    print(name)
    for x in sorted(s)[:8]:
        print(x)
print("--- first diffs in time")
d = sorted([("E",) + x for x in es - ms] + [("M",) + x for x in ms - es], key=lambda x: x[1])
for x in d[:12]:
    print(x[0], (x[1] - 1798200000 * 10**9) / 1e9, x[2:])
