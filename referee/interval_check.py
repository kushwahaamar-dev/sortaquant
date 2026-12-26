"""Checks sortaquant.stats against independent computations (scipy). Not part of the study.

uv run python referee/interval_check.py   (needs scipy; prints mismatch counts, all should be 0)
"""

import numpy as np
from scipy import stats as ss
from sortaquant import stats as st


def holm_reference(p: np.ndarray, alpha: float = 0.05) -> list[bool]:
    rejected = np.zeros(len(p), dtype=bool)
    for rank, i in enumerate(np.argsort(p)):
        if p[i] > alpha / (len(p) - rank):
            break
        rejected[i] = True
    return list(rejected)


def main() -> None:
    rng = np.random.default_rng(3)
    worst = max(
        abs(st.t_quantile(p, df) - ss.t.ppf(p, df)) / max(1.0, abs(ss.t.ppf(p, df)))
        for df in (*range(1, 40), 100, 1000)
        for p in (0.5, 0.8, 0.9, 0.95, 0.975, 0.99, 0.999, 0.9999, 0.00001)
    )
    print("largest relative error of t_quantile:", worst)
    bad = 0
    for _ in range(2000):
        n = int(rng.integers(2, 25))
        traded = np.exp(rng.normal(0, 0.7, n))
        net = rng.normal(-2e-4, 3e-4, n) * traded
        got = st.ratio_estimate(net, traded, 0.95, "t_allow")
        ratio = net.sum() / traded.sum()
        se = np.sqrt(np.var((net - ratio * traded) / traded.mean(), ddof=1) / n) * np.sqrt(1.3 / 0.7)
        half = ss.t.ppf(0.975, n - 1) * se
        bad += not (
            np.isclose(got.lo / 1e4, ratio - half, atol=1e-14)
            and np.isclose(got.hi / 1e4, ratio + half, atol=1e-14)
        )
    print("ratio_estimate intervals that differ from the reference:", bad)
    bad = 0
    for _ in range(3000):
        p = rng.random(int(rng.integers(1, 40))) ** int(rng.integers(1, 6))
        bad += st.holm(list(p)) != holm_reference(p)
    print("holm results that differ from the reference:", bad)


if __name__ == "__main__":
    main()
