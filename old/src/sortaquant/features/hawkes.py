"""Hawkes Process Branching Ratio Estimator for High-Frequency Flow (Bacry et al. 2015).

Estimates trade arrival self-excitation intensity and branching ratio n = alpha / beta.
When n approaches 1, the market experiences cascading order book feedback.
"""

from __future__ import annotations

from collections import deque
import logging
import math
from typing import Deque, Tuple
import numpy as np
from scipy.optimize import minimize

logger = logging.getLogger(__name__)


class HawkesIntensityEstimator:
    """Estimates 1D Hawkes process parameters (mu, alpha, beta) and branching ratio n = alpha / beta."""

    def __init__(self, window_size: int = 200):
        self.window_size = window_size
        self._timestamps_s: Deque[float] = deque(maxlen=window_size)
        self._cached_branching_ratio: float = 0.2
        self._updates_since_fit: int = 0

    def update(self, timestamp_ns: int) -> float:
        self._timestamps_s.append(timestamp_ns * 1e-9)
        self._updates_since_fit += 1
        if self._updates_since_fit >= 25 and len(self._timestamps_s) >= 40:
            self._fit()
            self._updates_since_fit = 0
        return self.branching_ratio

    @property
    def branching_ratio(self) -> float:
        return min(0.99, max(0.01, self._cached_branching_ratio))

    def _fit(self) -> None:
        """Maximum Likelihood Estimation of 1D Hawkes Process with analytical gradient."""
        ts = list(self._timestamps_s)
        n_events = len(ts)
        t0 = ts[0]
        T = ts[-1] - t0
        if T <= 1e-6 or n_events < 20:
            return

        dts = [ts[i] - ts[i - 1] for i in range(1, n_events)]
        mean_dt = T / (n_events - 1)
        if mean_dt <= 1e-6:
            return

        t_rem = [ts[-1] - ti for ti in ts]
        beta_init = 1.0 / (2.0 * mean_dt)
        alpha_init = 0.3 * beta_init
        mu_init = max(0.1, (n_events / T) * 0.7)

        exp = math.exp
        log = math.log

        def nll_and_grad(params: np.ndarray) -> Tuple[float, np.ndarray]:
            mu = float(params[0])
            alpha = float(params[1])
            beta = float(params[2])
            if mu <= 1e-6 or alpha <= 1e-6 or beta <= 1e-6 or alpha >= beta:
                return 1e9, np.zeros(3, dtype=np.float64)

            r = 0.0
            dr_dbeta = 0.0
            ll = log(mu)
            d_ll_dmu = 1.0 / mu
            d_ll_dalpha = 0.0
            d_ll_dbeta = 0.0

            for dt in dts:
                decay = exp(-beta * dt)
                rp1 = r + 1.0
                r_next = decay * rp1
                dr_dbeta = decay * (dr_dbeta - dt * rp1)
                r = r_next
                lam_i = mu + alpha * r
                if lam_i <= 1e-9:
                    return 1e9, np.zeros(3, dtype=np.float64)
                inv_lam = 1.0 / lam_i
                ll += log(lam_i)
                d_ll_dmu += inv_lam
                d_ll_dalpha += r * inv_lam
                d_ll_dbeta += alpha * dr_dbeta * inv_lam

            sum_one_minus_e = 0.0
            sum_tau_e = 0.0
            for tau in t_rem:
                e = exp(-beta * tau)
                sum_one_minus_e += 1.0 - e
                sum_tau_e += tau * e

            inv_beta = 1.0 / beta
            integral = mu * T + (alpha * inv_beta) * sum_one_minus_e
            d_int_dalpha = inv_beta * sum_one_minus_e
            d_int_dbeta = alpha * (beta * sum_tau_e - sum_one_minus_e) * (inv_beta * inv_beta)

            grad = np.array(
                [T - d_ll_dmu, d_int_dalpha - d_ll_dalpha, d_int_dbeta - d_ll_dbeta],
                dtype=np.float64,
            )
            return -(ll - integral), grad

        init_params = np.array([mu_init, alpha_init, beta_init], dtype=np.float64)
        bounds = [(1e-4, 500.0), (1e-4, 500.0), (1e-3, 1000.0)]

        try:
            res = minimize(
                nll_and_grad,
                init_params,
                jac=True,
                bounds=bounds,
                method="L-BFGS-B",
                options={"maxiter": 30},
            )
            if res.success:
                _, alpha_opt, beta_opt = res.x
                self._cached_branching_ratio = float(alpha_opt / beta_opt)
        except Exception:
            logger.warning("Hawkes fit failed, keeping previous branching ratio", exc_info=True)
