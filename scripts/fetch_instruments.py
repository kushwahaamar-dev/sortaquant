"""Save tick, lot and minimum order for the 36 pairs from Binance.US's public exchangeInfo.

Usage: python3 scripts/fetch_instruments.py [output.json]
The output name carries the date, because the exchange changes these values.
"""

import datetime
import json
import sys
import urllib.request

URL = "https://api.binance.us/api/v3/exchangeInfo"
PAIRS = [
    "btcusdt",
    "btcusd",
    "btcusdc",
    "ethusdt",
    "ethusd",
    "xrpusdt",
    "xrpusd",
    "zecusdt",
    "zecusd",
    "solusdt",
    "solusd",
    "pumpusdt",
    "adausdt",
    "adausd",
    "dogeusdt",
    "dogeusd",
    "ltcusdt",
    "hbarusdt",
    "hbarusd",
    "xlmusdt",
    "xlmusd",
    "algousdt",
    "suiusdt",
    "suiusd",
    "linkusdt",
    "linkusd",
    "bnbusd",
    "bnbusdt",
    "avaxusdt",
    "avaxusd",
    "hypeusd",
    "vetusdt",
    "dashusdt",
    "usdtusd",
    "usdcusd",
    "usdcusdt",
]
# Binance.com bookTicker streams the recorder keeps, by base asset.
LEADER_BASES = set(
    [
        "btc",
        "eth",
        "xrp",
        "zec",
        "sol",
        "pump",
        "ada",
        "doge",
        "ltc",
        "hbar",
        "xlm",
        "algo",
        "sui",
        "link",
        "bnb",
        "avax",
        "vet",
        "dash",
    ]
)
# Categories from the fee notice effective 2027-01-15.
STABLE = {"USDTUSD", "USDCUSD", "USDCUSDT"}
BITCOIN = {"BTCUSD", "BTCUSDT", "BTCUSDC"}
MAJOR = {
    "ETHUSD",
    "ETHUSDT",
    "ETHUSDC",
    "SOLUSD",
    "SOLUSDT",
    "SOLUSDC",
    "BNBUSD",
    "BNBUSDT",
    "XRPUSD",
    "XRPUSDT",
}


def fee_class(symbol: str) -> str:
    if symbol in STABLE:
        return "stablecoin"
    if symbol in BITCOIN:
        return "bitcoin"
    return "major" if symbol in MAJOR else "other"


def trim(value: str) -> str:
    return value.rstrip("0").rstrip(".") if "." in value else value


def main() -> None:
    with urllib.request.urlopen(URL, timeout=30) as response:
        info = json.load(response)
    by_symbol = {s["symbol"]: s for s in info["symbols"]}
    rows = []
    for pair in PAIRS:
        symbol = pair.upper()
        entry = by_symbol[symbol]
        filters = {f["filterType"]: f for f in entry["filters"]}
        base = entry["baseAsset"]
        leader = f"{base}USDT" if base.lower() in LEADER_BASES and fee_class(symbol) != "stablecoin" else None
        rows.append(
            {
                "symbol": symbol,
                "base": base,
                "quote": entry["quoteAsset"],
                "tick": trim(filters["PRICE_FILTER"]["tickSize"]),
                "lot": trim(filters["LOT_SIZE"]["stepSize"]),
                "min_qty": trim(filters["LOT_SIZE"]["minQty"]),
                "min_notional": trim(filters["MIN_NOTIONAL"]["minNotional"]),
                "fee_class": fee_class(symbol),
                "leader": leader,
            }
        )
    out = {
        "source": URL,
        "fetched": datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d"),
        "instruments": rows,
    }
    path = sys.argv[1] if len(sys.argv) > 1 else f"engine/data/instruments-{out['fetched']}.json"
    with open(path, "w") as fh:
        json.dump(out, fh, indent=1)
        fh.write("\n")
    print(f"wrote {len(rows)} instruments to {path}")


if __name__ == "__main__":
    main()
