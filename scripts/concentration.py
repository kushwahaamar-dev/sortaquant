"""How much of the pooled result is a few pairs, from the exploratory grid. Writes docs/concentration.json.

    uv run python scripts/concentration.py

The pooled number divides all money earned by all money traded, so busy pairs count more. This shows which
pairs those are and what the pooled number is without the Bitcoin pairs and without the Bitcoin and Ethereum
pairs (BTCUSDT and BTCUSD are one market quoted two ways, and so are ETHUSDT and ETHUSD).
"""

import json
from pathlib import Path

HEADLINE = "plain-strict-100ms-free"
NET, FILLS, TRADED = 0, 1, 2  # positions in a pair's row, as in explore.PAIR_KEYS


def main() -> None:
    grid = json.loads(Path("docs/exploratory-grid.json").read_text())
    assert grid["pair_keys"][NET] == "net" and grid["pair_keys"][FILLS] == "maker_n"
    assert grid["pair_keys"][TRADED] == "maker_notional"
    totals: dict[str, list[float]] = {}
    for chunk in grid["pairs"][HEADLINE]:
        for symbol, row in chunk.items():
            entry = totals.setdefault(symbol, [0.0, 0.0, 0.0])
            for i, at in enumerate((NET, FILLS, TRADED)):
                entry[i] += row[at]

    def pooled(skip: tuple[str, ...]) -> float:
        kept = [v for s, v in totals.items() if not s.startswith(skip)]
        return 1e4 * sum(v[0] for v in kept) / sum(v[2] for v in kept)

    fills = sum(v[1] for v in totals.values())
    ranked = sorted(totals.items(), key=lambda kv: -kv[1][1])
    btc = sum(v[1] for s, v in totals.items() if s.startswith("BTC"))
    out = {
        "config": HEADLINE,
        "pairs_with_fills": sum(1 for v in totals.values() if v[1]),
        "fills": int(fills),
        "btc_fill_share": btc / fills,
        "top3_fill_share": sum(v[1] for _, v in ranked[:3]) / fills,
        "top3": [s for s, _ in ranked[:3]],
        "pooled_bp": pooled(()),
        "pooled_without_btc_bp": pooled(("BTC",)),
        "pooled_without_btc_eth_bp": pooled(("BTC", "ETH")),
        "share_of_fills": {s: round(v[1] / fills, 4) for s, v in ranked[:10]},
    }
    Path("docs/concentration.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
