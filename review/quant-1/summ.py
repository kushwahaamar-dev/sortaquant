# ruff: noqa
import json, sys

e = json.load(open(sys.argv[1]))
for p in e["pairs"]:
    sym = p["symbol"]
    mk = sum(
        float(f["price"]) * float(f["qty"]) for f in e["fills"] if f["pair"] == sym and f["kind"] == "maker"
    )
    un = sum(
        float(f["price"]) * float(f["qty"]) for f in e["fills"] if f["pair"] == sym and f["kind"] != "maker"
    )
    nf = sum(1 for f in e["fills"] if f["pair"] == sym and f["kind"] == "maker")
    print(
        sym,
        "maker fills",
        nf,
        "maker$",
        round(mk, 1),
        "unwind$",
        round(un, 1),
        "net",
        p["net_quote"],
        "bp",
        round(float(p["net_quote"]) / mk * 1e4, 3),
        "orders_sent",
        sum(m["orders_sent"] for m in e["minutes"] if m["pair"] == sym),
    )
