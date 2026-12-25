"""Made-up days for testing the statistics: how often an interval holds the truth, and how small an edge a
few weeks can show.

The made-up days have what real ones are expected to have: volume that comes in streaks, an edge that drifts
from day to day
and is worse on busy days, and tails heavier than a bell curve. None of it is estimated from data; the
settings are stated
wherever a result is quoted.
"""

from dataclasses import dataclass

import numpy as np

from sortaquant.stats import Floats, ratio_estimate


@dataclass(frozen=True)
class World:
    """How the made-up days behave. Edges are in basis points."""

    phi: float = 0.4
    """Day-to-day carry-over of both volume and edge, as in an AR(1) series."""
    heavy_tails: bool = True
    """Student's t with 3 degrees of freedom for the edge shocks, instead of normal. Volume stays log-
    normal."""
    edge_bp: float = 0.0
    drift_sd_bp: float = 1.0
    """How far the edge wanders from day to day, as a standard deviation."""
    noise_sd_bp: float = 1.0
    """Extra noise on each day's edge."""
    volume_sd: float = 0.5
    """Standard deviation of log traded money."""
    busy_day_corr: float = -0.4
    """Correlation between the volume shock and the edge shock: busy days are worse."""


def _shocks(rng: np.random.Generator, shape: tuple[int, ...], heavy: bool) -> Floats:
    if heavy:
        return np.asarray(rng.standard_t(3, size=shape) / np.sqrt(3.0), dtype=np.float64)
    return np.asarray(rng.standard_normal(shape), dtype=np.float64)


def _ar1(shocks: Floats, phi: float) -> Floats:
    """Unit-variance AR(1) along the last axis, started from its stationary distribution."""
    out = np.empty_like(shocks)
    scale = np.sqrt(1 - phi * phi)
    out[..., 0] = shocks[..., 0]
    for i in range(1, shocks.shape[-1]):
        out[..., i] = phi * out[..., i - 1] + scale * shocks[..., i]
    return out


def make_days(rng: np.random.Generator, world: World, days: int, series: int = 1) -> tuple[Floats, Floats]:
    """`series` independent runs of `days` days: (money earned, money traded), each of shape (series,
    days)."""
    shape = (series, days)
    volume_shock = _shocks(rng, shape, heavy=False)
    edge_shock = world.busy_day_corr * volume_shock + np.sqrt(1 - world.busy_day_corr**2) * _shocks(
        rng, shape, world.heavy_tails
    )
    traded = np.exp(world.volume_sd * _ar1(volume_shock, world.phi))
    edge = (
        world.edge_bp
        + world.drift_sd_bp * _ar1(edge_shock, world.phi)
        + world.noise_sd_bp * _shocks(rng, shape, world.heavy_tails)
    )
    return edge / 1e4 * traded, traded


def true_edge_bp(world: World, seed: int = 1) -> float:
    """What the ratio of total earned to total traded settles at with very many days."""
    net, traded = make_days(np.random.default_rng(seed), world, 2000, series=500)
    return float(net.sum() / traded.sum() * 1e4)


@dataclass(frozen=True)
class Coverage:
    days: int
    reps: int
    covered: float
    se: float
    mean_width_bp: float


def coverage(
    world: World, days: int, reps: int, method: str = "t", level: float = 0.95, seed: int = 0
) -> Coverage:
    """How often the interval from `ratio_estimate` holds the true value, over `reps` made-up runs of `days`
    days."""
    rng = np.random.default_rng(seed)
    truth = true_edge_bp(world)
    net, traded = make_days(rng, world, days, series=reps)
    hits = 0
    width = 0.0
    for i in range(reps):
        result = ratio_estimate(net[i], traded[i], level, method, rng)
        hits += result.lo <= truth <= result.hi
        width += result.hi - result.lo
    share = hits / reps
    return Coverage(days, reps, share, float(np.sqrt(share * (1 - share) / reps)), width / reps)
