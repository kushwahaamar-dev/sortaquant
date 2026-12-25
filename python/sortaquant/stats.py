"""Intervals and tests for the study. The unit is a UTC day: money earned and money traded are added up per
day,
and everything below treats the days as the sample. See docs/STUDY.md for why."""

import math
from dataclasses import dataclass
from functools import cache

import numpy as np
from numpy.typing import NDArray

Floats = NDArray[np.float64]

BP = 1e4
DEPENDENCE = 0.3
ALLOWANCE = math.sqrt((1 + DEPENDENCE) / (1 - DEPENDENCE))
"""Standard errors are widened as if each day's pull were an AR(1) series with this carry-over from day to
day."""


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (Lentz's method)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 / _nonzero(1.0 + aa * d)
        c = _nonzero(1.0 + aa / c)
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 / _nonzero(1.0 + aa * d)
        c = _nonzero(1.0 + aa / c)
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return h


def _nonzero(x: float) -> float:
    return x if abs(x) > 1e-300 else 1e-300


def _inc_beta(a: float, b: float, x: float) -> float:
    """The regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    )
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_cdf(x: float, df: float) -> float:
    """P(T <= x) for Student's t with df degrees of freedom."""
    if x == 0.0:
        return 0.5
    tail = 0.5 * _inc_beta(df / 2, 0.5, df / (df + x * x))
    return 1.0 - tail if x > 0 else tail


@cache
def t_quantile(p: float, df: float) -> float:
    """The x with P(T <= x) = p, found by bisection."""
    if not 0.0 < p < 1.0:
        raise ValueError("p must be strictly between 0 and 1")
    lo, hi = -1.0, 1.0
    while t_cdf(lo, df) > p:
        lo *= 2
    while t_cdf(hi, df) < p:
        hi *= 2
    for _ in range(80):
        mid = (lo + hi) / 2
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


@dataclass(frozen=True)
class Estimate:
    """A ratio of money earned to money traded, in basis points, with an interval."""

    bp: float
    lo: float
    hi: float
    se: float
    days: int
    p_above_zero: float


def _influence(net: Floats, traded: Floats) -> tuple[float, Floats]:
    """The ratio of the sums, and each day's pull on it. The pulls average to zero."""
    ratio = float(net.sum() / traded.sum())
    return ratio, (net - ratio * traded) / traded.mean()


def _check(*arrays: Floats) -> None:
    sizes = {len(a) for a in arrays}
    if len(sizes) != 1 or sizes.pop() < 2:
        raise ValueError("need the same number of days, at least two, in every array")
    if any(a.sum() <= 0 for a in arrays[1::2]):
        raise ValueError("no money was traded")


def _estimate(
    ratio: float, pulls: Floats, level: float, method: str, rng: np.random.Generator | None
) -> Estimate:
    days = len(pulls)
    se = _standard_error(pulls, method)
    tstat = ratio / se if se > 0 else math.copysign(math.inf, ratio)
    p_above = 1.0 - t_cdf(tstat, days - 1) if math.isfinite(tstat) else float(ratio <= 0)
    if method in ("t", "t_allow"):
        half = t_quantile(1 - (1 - level) / 2, days - 1) * se
        lo, hi = ratio - half, ratio + half
    elif method == "boot":
        lo, hi = _bootstrap(ratio, pulls, level, rng or np.random.default_rng(0))
    else:
        raise ValueError(f"unknown method {method!r}")
    return Estimate(ratio * BP, lo * BP, hi * BP, se * BP, days, p_above)


def _standard_error(pulls: Floats, method: str) -> float:
    days = len(pulls)
    squares = float(pulls @ pulls)
    return math.sqrt(squares / (days - 1) / days) * (ALLOWANCE if method == "t_allow" else 1.0)


def _bootstrap(ratio: float, pulls: Floats, level: float, rng: np.random.Generator) -> tuple[float, float]:
    """Percentile interval from resampling whole days with replacement."""
    days = len(pulls)
    draws = pulls[rng.integers(0, days, size=(4000, days))].mean(axis=1)
    alpha = (1 - level) / 2
    lo, hi = np.quantile(draws, [alpha, 1 - alpha])
    return ratio + float(lo), ratio + float(hi)


def ratio_estimate(
    net: Floats,
    traded: Floats,
    level: float = 0.95,
    method: str = "t",
    rng: np.random.Generator | None = None,
) -> Estimate:
    """Net basis points per unit traded over all the days, with a two-sided interval.

    `net` is money earned per day and `traded` is money traded per day. The interval comes from each day's
    pull on the ratio,
    treated as a sample of days: Student's t ("t") or resampling days ("boot").
    """
    _check(net, traded)
    ratio, pulls = _influence(net, traded)
    return _estimate(ratio, pulls, level, method, rng)


def paired_estimate(
    net_a: Floats,
    traded_a: Floats,
    net_b: Floats,
    traded_b: Floats,
    level: float = 0.95,
    method: str = "t",
    rng: np.random.Generator | None = None,
) -> Estimate:
    """How much better A did than B, in basis points of its own traded money, on the same days."""
    _check(net_a, traded_a, net_b, traded_b)
    ratio_a, pulls_a = _influence(net_a, traded_a)
    ratio_b, pulls_b = _influence(net_b, traded_b)
    return _estimate(ratio_a - ratio_b, pulls_a - pulls_b, level, method, rng)


def holm(p_values: list[float], alpha: float = 0.05) -> list[bool]:
    """Holm's step-down procedure: which hypotheses are rejected with the family error rate held at alpha."""
    order = sorted(range(len(p_values)), key=lambda i: p_values[i])
    rejected = [False] * len(p_values)
    for rank, i in enumerate(order):
        if p_values[i] > alpha / (len(p_values) - rank):
            break
        rejected[i] = True
    return rejected
