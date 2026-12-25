//! Bayesian online change-point detection (Adams and MacKay 2007) on returns that are already divided by their
//! recent volatility. Normal-inverse-gamma prior, so each run length predicts with a Student t.

use crate::math;

pub const MAX_RUN: usize = 120;
/// Run lengths up to this one count as "something just changed".
pub const SHORT_RUN: usize = 4;

#[derive(Clone, Debug)]
pub struct Bocpd {
    hazard: f64,
    prior: (f64, f64, f64, f64),
    mean: Vec<f64>,
    kappa: Vec<f64>,
    beta: Vec<f64>,
    run: Vec<f64>,
    /// For each run length: the constant part of the log predictive density, and the power of the t kernel.
    log_const: Vec<f64>,
    power: Vec<f64>,
    alpha: Vec<f64>,
}

impl Bocpd {
    /// `prior` is (mean, kappa, alpha, beta).
    pub fn new(hazard: f64, prior: (f64, f64, f64, f64)) -> Bocpd {
        let (mean0, kappa0, alpha0, beta0) = prior;
        let n = MAX_RUN + 1;
        let alpha: Vec<f64> = (0..n).map(|r| alpha0 + 0.5 * r as f64).collect();
        let log_const = alpha
            .iter()
            .map(|&a| {
                let nu = 2.0 * a;
                math::ln_gamma(0.5 * (nu + 1.0)) - math::ln_gamma(0.5 * nu) - 0.5 * math::ln(nu * std::f64::consts::PI)
            })
            .collect();
        let power = alpha.iter().map(|&a| a + 0.5).collect();
        let mut run = vec![0.0; n];
        run[0] = 1.0;
        Bocpd {
            hazard,
            prior,
            mean: vec![mean0; n],
            kappa: vec![kappa0; n],
            beta: vec![beta0; n],
            run,
            log_const,
            power,
            alpha,
        }
    }

    pub fn reset(&mut self) {
        *self = Bocpd::new(self.hazard, self.prior);
    }

    /// Takes one standardised return and gives the probability that the last change was at most `SHORT_RUN` ago.
    pub fn update(&mut self, x: f64) -> f64 {
        let n = self.run.len();
        let mut grown = vec![0.0; n];
        let mut change = 0.0;
        for r in 0..n {
            let weight = self.run[r];
            if weight < 1e-300 {
                continue;
            }
            let d = x - self.mean[r];
            let k = self.kappa[r];
            let scale2 = self.beta[r] * (k + 1.0) / (self.alpha[r] * k);
            let q = d * d / (2.0 * self.alpha[r] * scale2);
            let log_pdf = self.log_const[r] - 0.5 * math::ln(scale2) - self.power[r] * math::ln(1.0 + q);
            let mass = weight * math::exp(log_pdf);
            change += mass * self.hazard;
            grown[(r + 1).min(n - 1)] += mass * (1.0 - self.hazard);
        }
        let total = change + grown.iter().sum::<f64>();
        if total.is_nan() || total <= 1e-300 {
            self.reset();
            return 1.0;
        }
        // New sufficient statistics: run r+1 comes from run r; the last run absorbs itself.
        for r in (1..n).rev() {
            let from = if r == n - 1 { r } else { r - 1 };
            let (m, k, b) = (self.mean[from], self.kappa[from], self.beta[from]);
            let d = x - m;
            self.beta[r] = b + k * d * d / (2.0 * (k + 1.0));
            self.mean[r] = (k * m + x) / (k + 1.0);
            self.kappa[r] = k + 1.0;
        }
        let (mean0, kappa0, _, beta0) = self.prior;
        self.mean[0] = mean0;
        self.kappa[0] = kappa0;
        self.beta[0] = beta0;
        grown[0] = change;
        for (slot, value) in self.run.iter_mut().zip(grown) {
            *slot = value / total;
        }
        self.run[..=SHORT_RUN].iter().sum()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    pub fn rng(seed: &mut u64) -> f64 {
        *seed ^= *seed << 13;
        *seed ^= *seed >> 7;
        *seed ^= *seed << 17;
        (*seed >> 11) as f64 / (1u64 << 53) as f64
    }

    fn gaussian(seed: &mut u64) -> f64 {
        let (u, v) = (rng(seed).max(1e-12), rng(seed));
        (-2.0 * u.ln()).sqrt() * (2.0 * std::f64::consts::PI * v).cos()
    }

    fn new() -> Bocpd {
        Bocpd::new(1.0 / 120.0, (0.0, 0.1, 2.0, 2.0))
    }

    #[test]
    fn quiet_noise_leaves_the_short_run_mass_small() {
        let mut seed = 12345;
        let mut model = new();
        let mut high = 0;
        for t in 0..2000 {
            let mass = model.update(gaussian(&mut seed));
            if t > 60 && mass > 0.5 {
                high += 1;
            }
        }
        assert!(high < 10, "{high}");
    }

    #[test]
    fn a_big_step_is_noticed_at_once() {
        let mut seed = 99;
        let mut model = new();
        for _ in 0..300 {
            model.update(gaussian(&mut seed));
        }
        let mass = model.update(8.0);
        assert!(mass > 0.5, "{mass}");
    }

    #[test]
    fn the_mass_on_run_lengths_always_adds_up_to_one() {
        let mut seed = 7;
        let mut model = new();
        for _ in 0..500 {
            model.update(2.0 * gaussian(&mut seed));
            let sum: f64 = model.run.iter().sum();
            assert!((sum - 1.0).abs() < 1e-9, "{sum}");
        }
    }
}
