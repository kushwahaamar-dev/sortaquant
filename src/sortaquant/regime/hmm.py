"""Four-State Hidden Markov Model (HMM) with Baum-Welch and Log-Sum-Exp Forward Filter.

Regimes:
R1: Calm / Mean-Reverting
R2: Trending / Informed
R3: High-Vol / Stress
R4: Structural Break / Flash Crash
"""

from __future__ import annotations

import math
from typing import List, Optional
import numpy as np

_TWO_PI = 2.0 * math.pi


class FourStateHMM:
    """4-State HMM with Gaussian emissions and numerically stabilized forward filtering."""

    def __init__(
        self,
        n_features: int = 7,
        initial_pi: Optional[np.ndarray] = None,
        transition_matrix: Optional[np.ndarray] = None,
        means: Optional[np.ndarray] = None,
        covariances: Optional[np.ndarray] = None,
    ):
        self.n_states = 4
        self.n_features = n_features

        self.pi = (
            np.array([0.70, 0.20, 0.08, 0.02], dtype=np.float64)
            if initial_pi is None
            else np.asarray(initial_pi, dtype=np.float64)
        )

        if transition_matrix is None:
            self.A_base = np.array(
                [
                    [0.985, 0.010, 0.004, 0.001],  # R1
                    [0.020, 0.965, 0.012, 0.003],  # R2
                    [0.015, 0.020, 0.950, 0.015],  # R3
                    [0.050, 0.020, 0.080, 0.850],  # R4
                ],
                dtype=np.float64,
            )
        else:
            self.A_base = np.asarray(transition_matrix, dtype=np.float64)

        if means is None:
            self.means = np.array(
                [
                    [0.05, 0.80, 0.00, 0.15, 0.00, -0.20, 0.15],
                    [0.10, 1.20, 0.35, 0.35, 1.50, 0.40, 0.45],
                    [0.45, 3.50, 0.00, 0.65, 0.00, 0.10, 0.70],
                    [1.20, 9.00, -0.70, 0.90, -2.50, 0.80, 0.92],
                ],
                dtype=np.float64,
            )
        else:
            self.means = np.asarray(means, dtype=np.float64)

        if covariances is None:
            self.variances = np.array(
                [
                    [0.01, 0.10, 0.05, 0.01, 0.25, 0.05, 0.02],
                    [0.02, 0.25, 0.10, 0.03, 0.50, 0.10, 0.04],
                    [0.15, 1.00, 0.20, 0.05, 1.00, 0.15, 0.05],
                    [0.50, 4.00, 0.30, 0.02, 2.00, 0.25, 0.02],
                ],
                dtype=np.float64,
            )
        else:
            self.variances = np.asarray(covariances, dtype=np.float64)

        self._refresh_caches()

    def _refresh_caches(self) -> None:
        self._A_safe = np.maximum(self.A_base, 1e-12)
        self._inv_var = 1.0 / self.variances
        self._log_norm = np.sum(np.log(_TWO_PI * self.variances), axis=1)

    def compute_log_emission(self, x: np.ndarray, state: int) -> float:
        """Computes log N(x; mu_state, diag_sigma_state)."""
        diff = x - self.means[state]
        var = self.variances[state]
        return float(-0.5 * np.sum((diff * diff) / var + np.log(_TWO_PI * var)))

    def _compute_all_log_emissions(self, x: np.ndarray) -> np.ndarray:
        diff = x - self.means
        return -0.5 * (np.sum((diff * diff) * self._inv_var, axis=1) + self._log_norm)

    def get_tilted_transition_matrix(self, z_vix: float = 0.0, event_risk: int = 0) -> np.ndarray:
        """Tilts the transition matrix A toward R3 and R4 when macro volatility / event risk is elevated."""
        pos_vix = max(0.0, z_vix)
        pos_event = max(0, event_risk)
        if pos_vix < 1e-6 and pos_event == 0:
            return self.A_base.copy()

        tilt_r3 = math.exp(pos_vix * 0.35 + pos_event * 0.8)
        tilt_r4 = math.exp(pos_vix * 0.50 + pos_event * 1.5)

        A_tilted = self.A_base.copy()
        A_tilted[:, 2] *= tilt_r3
        A_tilted[:, 3] *= tilt_r4
        A_tilted /= A_tilted.sum(axis=1, keepdims=True)
        return A_tilted

    def forward_filter_step(
        self,
        current_pi: np.ndarray,
        x: np.ndarray,
        z_vix: float = 0.0,
        event_risk: int = 0,
    ) -> np.ndarray:
        """Computes online stabilized forward update via scaled linear-space filtering."""
        if z_vix <= 1e-6 and event_risk <= 0:
            A = self._A_safe
        else:
            A = np.maximum(self.get_tilted_transition_matrix(z_vix=z_vix, event_risk=event_risk), 1e-12)

        pi_safe = np.maximum(current_pi, 1e-12)
        prior = pi_safe @ A
        log_emit = self._compute_all_log_emissions(x)
        emit = np.exp(log_emit - float(log_emit.max()))

        posterior = prior * emit
        total = float(posterior.sum())
        if total > 0.0:
            posterior /= total
        else:
            posterior = np.full(self.n_states, 1.0 / self.n_states, dtype=np.float64)

        posterior = np.maximum(posterior, 1e-6)
        posterior /= float(posterior.sum())
        return posterior

    def fit_offline(self, observations: List[np.ndarray], max_iters: int = 15) -> None:
        """Baum-Welch (EM) fitting algorithm using Rabiner-scaled forward-backward."""
        if len(observations) < 50:
            return

        X = np.asarray(observations, dtype=np.float64)
        T = X.shape[0]
        A = self._A_safe
        pi0 = np.maximum(self.pi, 1e-12)

        alpha = np.empty((T, self.n_states), dtype=np.float64)
        beta = np.empty((T, self.n_states), dtype=np.float64)

        for _ in range(max_iters):
            diff_all = X[:, None, :] - self.means[None, :, :]
            log_emit = -0.5 * (
                np.sum((diff_all * diff_all) * self._inv_var[None, :, :], axis=2)
                + self._log_norm[None, :]
            )
            emit = np.exp(log_emit - log_emit.max(axis=1, keepdims=True))

            # Scaled forward pass
            a = pi0 * emit[0]
            s = float(a.sum())
            alpha[0] = a / s if s > 0.0 else 0.25
            for t in range(1, T):
                a = (alpha[t - 1] @ A) * emit[t]
                s = float(a.sum())
                alpha[t] = a / s if s > 0.0 else 0.25

            # Scaled backward pass
            beta[T - 1] = 1.0
            for t in range(T - 2, -1, -1):
                b = A @ (emit[t + 1] * beta[t + 1])
                s = float(b.sum())
                beta[t] = b / s if s > 0.0 else 0.25

            # Smoothed state probabilities
            gamma = alpha * beta
            gamma_sum = gamma.sum(axis=1, keepdims=True)
            gamma = np.where(gamma_sum > 0.0, gamma / np.where(gamma_sum > 0.0, gamma_sum, 1.0), 0.25)

            # M-step
            w_sums = gamma.sum(axis=0)
            for k in range(self.n_states):
                w_sum = float(w_sums[k])
                if w_sum > 1e-4:
                    gk = gamma[:, k : k + 1]
                    self.means[k] = np.sum(gk * X, axis=0) / w_sum
                    diff = X - self.means[k]
                    self.variances[k] = np.maximum(np.sum(gk * (diff * diff), axis=0) / w_sum, 1e-4)

            self._refresh_caches()
