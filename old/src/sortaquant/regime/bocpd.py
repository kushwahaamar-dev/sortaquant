"""Bayesian Online Changepoint Detection (BOCPD) (Adams & MacKay 2007).

Provides zero-latency changepoint override alarms to protect against violent regime shifts.
"""

from __future__ import annotations

import math
import numpy as np
from scipy.special import gammaln


class BOCPDetector:
    """Online changepoint detection under Gaussian conjugate model."""

    def __init__(
        self,
        hazard_rate: float = 100.0,
        mu0: float = 0.0,
        kappa0: float = 1.0,
        alpha0: float = 1.0,
        beta0: float = 1.0,
        alarm_threshold: float = 0.80,
    ):
        self.hazard_rate = hazard_rate
        self.alarm_threshold = alarm_threshold

        self.mu0 = mu0
        self.kappa0 = kappa0
        self.alpha0 = alpha0
        self.beta0 = beta0

        # Precomputed prior predictive constants
        self._df0 = 2.0 * alpha0
        self._scale0 = math.sqrt(max((beta0 * (kappa0 + 1.0)) / (alpha0 * kappa0), 1e-12))
        self._log_c0 = float(
            gammaln((self._df0 + 1.0) * 0.5)
            - gammaln(self._df0 * 0.5)
            - 0.5 * math.log(self._df0 * math.pi)
            - math.log(self._scale0)
        )

        # Cached table for gammaln((df+1)/2) - gammaln(df/2) - 0.5*log(df*pi)
        # indexed by run-length step k where alpha = alpha0 + 0.5 * k.
        self._lgamma_table = np.empty(0, dtype=np.float64)
        self._ensure_lgamma_table(256)

        self.R = np.array([1.0], dtype=np.float64)
        self.mu = np.array([mu0], dtype=np.float64)
        self.kappa = np.array([kappa0], dtype=np.float64)
        self.alpha = np.array([alpha0], dtype=np.float64)
        self.beta = np.array([beta0], dtype=np.float64)
        self._steps = np.array([0], dtype=np.int64)

        self._last_alarm: bool = False
        self._changepoint_prob: float = 0.0

    def _ensure_lgamma_table(self, size: int) -> None:
        cur = len(self._lgamma_table)
        if size <= cur:
            return
        new_size = max(size, cur * 2, 256)
        ks = np.arange(cur, new_size, dtype=np.float64)
        df = 2.0 * (self.alpha0 + 0.5 * ks)
        vals = gammaln((df + 1.0) * 0.5) - gammaln(df * 0.5) - 0.5 * np.log(df * math.pi)
        self._lgamma_table = np.concatenate((self._lgamma_table, vals))

    @property
    def changepoint_probability(self) -> float:
        return self._changepoint_prob

    @property
    def has_alarm(self) -> bool:
        return self._last_alarm

    def _pred_prob(self, x: float) -> np.ndarray:
        """Student-t predictive probability density for observation x given sufficient statistics."""
        df = 2.0 * self.alpha
        scale_sq = (self.beta * (self.kappa + 1.0)) / (self.alpha * self.kappa)
        scale = np.sqrt(np.maximum(scale_sq, 1e-12))

        max_step = int(self._steps.max()) + 1
        if max_step > len(self._lgamma_table):
            self._ensure_lgamma_table(max_step)

        diff = (x - self.mu) / scale
        log_c = self._lgamma_table[self._steps] - np.log(scale)
        log_p = log_c - ((df + 1.0) * 0.5) * np.log(1.0 + (diff * diff) / df)
        return np.exp(np.clip(log_p, -100.0, 50.0))

    def update(self, x: float) -> bool:
        """Updates run-length distribution with scalar observation x.

        Returns True if changepoint alarm is triggered.
        """
        pi_x = self._pred_prob(x)
        H = 1.0 / self.hazard_rate
        growth_probs = self.R * pi_x * (1.0 - H)

        # Prior predictive probability for r_t = 0
        diff_0 = (x - self.mu0) / self._scale0
        log_p_0 = self._log_c0 - ((self._df0 + 1.0) * 0.5) * math.log(1.0 + (diff_0 * diff_0) / self._df0)
        pi_prior = math.exp(min(50.0, max(-100.0, log_p_0)))

        # Since sum(self.R) == 1.0, sum(self.R * H) == H
        cp_prob = H * pi_prior

        n = len(self.R)
        new_R = np.empty(n + 1, dtype=np.float64)
        new_R[0] = cp_prob
        new_R[1:] = growth_probs

        evidence = float(new_R.sum())
        if evidence > 1e-12:
            new_R /= evidence
        else:
            new_R.fill(0.0)
            new_R[0] = 1.0

        cp_prob_norm = float(new_R[0])

        # Truncate negligible run lengths while always retaining r_t = 0
        keep = new_R > 1e-5
        keep[0] = True
        new_R = new_R[keep]
        new_R /= float(new_R.sum())

        # Update hyperparameters only for kept indices
        kept_growth = keep[1:]
        k_prev = self.kappa[kept_growth]
        m_prev = self.mu[kept_growth]
        a_prev = self.alpha[kept_growth]
        b_prev = self.beta[kept_growth]
        s_prev = self._steps[kept_growth]

        k_new = k_prev + 1.0
        m_new = (k_prev * m_prev + x) / k_new
        a_new = a_prev + 0.5
        dx = x - m_prev
        b_new = b_prev + (k_prev * dx * dx) / (2.0 * k_new)
        s_new = s_prev + 1

        n_kept = len(new_R)
        self.R = new_R
        self.mu = np.empty(n_kept, dtype=np.float64)
        self.kappa = np.empty(n_kept, dtype=np.float64)
        self.alpha = np.empty(n_kept, dtype=np.float64)
        self.beta = np.empty(n_kept, dtype=np.float64)
        self._steps = np.empty(n_kept, dtype=np.int64)

        self.mu[0] = self.mu0
        self.kappa[0] = self.kappa0
        self.alpha[0] = self.alpha0
        self.beta[0] = self.beta0
        self._steps[0] = 0

        self.mu[1:] = m_new
        self.kappa[1:] = k_new
        self.alpha[1:] = a_new
        self.beta[1:] = b_new
        self._steps[1:] = s_new

        self._changepoint_prob = cp_prob_norm
        self._last_alarm = self._changepoint_prob >= self.alarm_threshold
        return self._last_alarm
