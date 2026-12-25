//! A three-state hidden Markov model with independent normal emissions, fitted by Baum-Welch. The start
//! probabilities, the whole transition matrix, the means and the variances are all learnt, and the states are
//! sorted by their volatility mean so state 0 is the calmest and state 2 the most stressed.

use serde::{Deserialize, Serialize};

use crate::math;

pub const STATES: usize = 3;
pub const DIM: usize = 3;
const VAR_FLOOR: f64 = 0.01;
const PROB_FLOOR: f64 = 1e-6;

pub type Obs = [f64; DIM];

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Hmm {
    pub start: [f64; STATES],
    pub trans: [[f64; STATES]; STATES],
    pub mean: [[f64; DIM]; STATES],
    pub var: [[f64; DIM]; STATES],
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct FitInfo {
    pub iterations: u32,
    pub observations: u64,
    pub sequences: u64,
    pub log_likelihood_per_observation: f64,
}

impl Hmm {
    /// Log density of an observation under each state, with the same constant removed from all of them.
    fn log_density(&self, x: &Obs) -> [f64; STATES] {
        let mut out = [0.0; STATES];
        for (s, slot) in out.iter_mut().enumerate() {
            let terms = x.iter().zip(&self.mean[s]).zip(&self.var[s]).map(|((x, m), v)| {
                let diff = x - m;
                math::ln(*v) + diff * diff / v
            });
            *slot = -0.5 * terms.sum::<f64>();
        }
        out
    }

    /// Scaled densities and the amount that was taken out (as a log) to keep them from underflowing.
    fn density(&self, x: &Obs) -> ([f64; STATES], f64) {
        let logs = self.log_density(x);
        let top = logs.iter().copied().fold(f64::NEG_INFINITY, f64::max);
        (logs.map(|l| math::exp(l - top)), top)
    }

    /// One step of the forward filter. `belief` is P(state) after the previous second, or `None` at the start.
    pub fn filter(&self, belief: Option<&[f64; STATES]>, x: &Obs) -> [f64; STATES] {
        let (b, _) = self.density(x);
        let mut next = [0.0; STATES];
        for j in 0..STATES {
            let prior = match belief {
                None => self.start[j],
                Some(p) => (0..STATES).map(|i| p[i] * self.trans[i][j]).sum(),
            };
            next[j] = prior * b[j];
        }
        let total: f64 = next.iter().sum();
        if total > 0.0 {
            next.map(|v| v / total)
        } else {
            self.start
        }
    }

    /// Fits to several sequences. Needs at least a few hundred observations to say anything.
    pub fn fit(sequences: &[Vec<Obs>], max_iterations: u32) -> (Hmm, FitInfo) {
        let mut model = Hmm::initial(sequences);
        let observations: usize = sequences.iter().map(Vec::len).sum();
        let mut last = f64::NEG_INFINITY;
        let mut iterations = 0;
        for _ in 0..max_iterations {
            let (next, log_likelihood) = model.em_step(sequences);
            iterations += 1;
            model = next;
            let per_obs = log_likelihood / observations as f64;
            if (per_obs - last).abs() < 1e-7 {
                last = per_obs;
                break;
            }
            last = per_obs;
        }
        model.sort_by_volatility();
        let info = FitInfo {
            iterations,
            observations: observations as u64,
            sequences: sequences.len() as u64,
            log_likelihood_per_observation: last,
        };
        (model, info)
    }

    /// Splits the observations into thirds by the first number (volatility) and starts from their moments.
    fn initial(sequences: &[Vec<Obs>]) -> Hmm {
        let mut all: Vec<Obs> = sequences.iter().flatten().copied().collect();
        all.sort_by(|a, b| a[0].total_cmp(&b[0]));
        let mut mean = [[0.0; DIM]; STATES];
        let mut var = [[1.0; DIM]; STATES];
        for s in 0..STATES {
            let part = &all[all.len() * s / STATES..all.len() * (s + 1) / STATES];
            if part.is_empty() {
                continue;
            }
            for d in 0..DIM {
                let m = part.iter().map(|x| x[d]).sum::<f64>() / part.len() as f64;
                let v = part.iter().map(|x| (x[d] - m) * (x[d] - m)).sum::<f64>() / part.len() as f64;
                mean[s][d] = m;
                var[s][d] = v.max(VAR_FLOOR);
            }
        }
        let mut trans = [[0.05; STATES]; STATES];
        for (s, row) in trans.iter_mut().enumerate() {
            row[s] = 0.9;
        }
        Hmm { start: [1.0 / STATES as f64; STATES], trans, mean, var }
    }

    /// One pass of Baum-Welch. Returns the updated model and the log likelihood of the data under the old one.
    fn em_step(&self, sequences: &[Vec<Obs>]) -> (Hmm, f64) {
        let mut start = [0.0; STATES];
        let mut trans = [[0.0; STATES]; STATES];
        let mut weight = [0.0; STATES];
        let mut sum = [[0.0; DIM]; STATES];
        let mut square = [[0.0; DIM]; STATES];
        let mut log_likelihood = 0.0;
        for seq in sequences.iter().filter(|s| !s.is_empty()) {
            let t_end = seq.len();
            let mut alpha = vec![[0.0; STATES]; t_end];
            let mut scale = vec![0.0; t_end];
            let dens: Vec<[f64; STATES]> = seq
                .iter()
                .map(|x| {
                    let (b, top) = self.density(x);
                    log_likelihood += top;
                    b
                })
                .collect();
            for t in 0..t_end {
                for j in 0..STATES {
                    let prior = if t == 0 {
                        self.start[j]
                    } else {
                        (0..STATES).map(|i| alpha[t - 1][i] * self.trans[i][j]).sum()
                    };
                    alpha[t][j] = prior * dens[t][j];
                }
                let c: f64 = alpha[t].iter().sum::<f64>().max(1e-300);
                scale[t] = c;
                log_likelihood += math::ln(c);
                for v in &mut alpha[t] {
                    *v /= c;
                }
            }
            let mut beta = vec![[1.0; STATES]; t_end];
            for t in (0..t_end - 1).rev() {
                for i in 0..STATES {
                    beta[t][i] = (0..STATES).map(|j| self.trans[i][j] * dens[t + 1][j] * beta[t + 1][j]).sum::<f64>()
                        / scale[t + 1];
                }
            }
            for t in 0..t_end {
                let gamma: [f64; STATES] = std::array::from_fn(|s| alpha[t][s] * beta[t][s]);
                let norm: f64 = gamma.iter().sum::<f64>().max(1e-300);
                for s in 0..STATES {
                    let g = gamma[s] / norm;
                    if t == 0 {
                        start[s] += g;
                    }
                    weight[s] += g;
                    for d in 0..DIM {
                        sum[s][d] += g * seq[t][d];
                        square[s][d] += g * seq[t][d] * seq[t][d];
                    }
                }
                if t + 1 < t_end {
                    for i in 0..STATES {
                        for j in 0..STATES {
                            trans[i][j] +=
                                alpha[t][i] * self.trans[i][j] * dens[t + 1][j] * beta[t + 1][j] / scale[t + 1];
                        }
                    }
                }
            }
        }
        let n_seq = sequences.iter().filter(|s| !s.is_empty()).count().max(1) as f64;
        let mut next = self.clone();
        for s in 0..STATES {
            next.start[s] = start[s] / n_seq;
            let row_total: f64 = trans[s].iter().sum();
            for (j, slot) in next.trans[s].iter_mut().enumerate() {
                let p = if row_total > 0.0 { trans[s][j] / row_total } else { self.trans[s][j] };
                *slot = p.max(PROB_FLOOR);
            }
            let norm: f64 = next.trans[s].iter().sum();
            next.trans[s] = next.trans[s].map(|p| p / norm);
            if weight[s] > 1e-9 {
                for d in 0..DIM {
                    let m = sum[s][d] / weight[s];
                    next.mean[s][d] = m;
                    next.var[s][d] = (square[s][d] / weight[s] - m * m).max(VAR_FLOOR);
                }
            }
        }
        (next, log_likelihood)
    }

    fn sort_by_volatility(&mut self) {
        let mut order: [usize; STATES] = std::array::from_fn(|i| i);
        order.sort_by(|&a, &b| self.mean[a][0].total_cmp(&self.mean[b][0]));
        let old = self.clone();
        for (new, &from) in order.iter().enumerate() {
            self.start[new] = old.start[from];
            self.mean[new] = old.mean[from];
            self.var[new] = old.var[from];
            for (new_j, &from_j) in order.iter().enumerate() {
                self.trans[new][new_j] = old.trans[from][from_j];
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn lcg(seed: &mut u64) -> f64 {
        *seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        (*seed >> 11) as f64 / (1u64 << 53) as f64
    }

    fn normal(seed: &mut u64) -> f64 {
        let (u, v) = (lcg(seed).max(1e-12), lcg(seed));
        (-2.0 * u.ln()).sqrt() * (2.0 * std::f64::consts::PI * v).cos()
    }

    /// A chain that stays in a state for about 100 steps, with well separated means.
    fn sample(len: usize, seed: u64) -> (Vec<Obs>, Vec<usize>) {
        let mut seed = seed;
        let means = [-1.0, 0.5, 2.0];
        let mut state = 0;
        let (mut xs, mut states) = (Vec::new(), Vec::new());
        for _ in 0..len {
            if lcg(&mut seed) < 0.01 {
                state = (state + 1 + (lcg(&mut seed) * 2.0) as usize) % STATES;
            }
            xs.push([means[state] + 0.3 * normal(&mut seed), 0.2 * normal(&mut seed), normal(&mut seed)]);
            states.push(state);
        }
        (xs, states)
    }

    #[test]
    fn it_learns_persistence_and_orders_the_states() {
        let (xs, _) = sample(20_000, 5);
        let (model, info) = Hmm::fit(&[xs], 80);
        for s in 0..STATES {
            assert!(model.trans[s][s] > 0.97, "{:?}", model.trans);
            assert!((model.trans[s].iter().sum::<f64>() - 1.0).abs() < 1e-9);
        }
        assert!((model.mean[0][0] + 1.0).abs() < 0.1 && (model.mean[2][0] - 2.0).abs() < 0.1, "{:?}", model.mean);
        assert!(info.iterations > 1);
    }

    #[test]
    fn sorting_moves_every_part_of_a_state_together() {
        let mut model = Hmm {
            start: [0.1, 0.2, 0.7],
            trans: [[0.8, 0.1, 0.1], [0.2, 0.6, 0.2], [0.3, 0.3, 0.4]],
            mean: [[2.0, 0.0, 0.0], [-1.0, 0.0, 0.0], [0.5, 0.0, 0.0]],
            var: [[1.0; DIM], [2.0; DIM], [3.0; DIM]],
        };
        model.sort_by_volatility();
        assert_eq!(model.mean.map(|m| m[0]), [-1.0, 0.5, 2.0]);
        assert_eq!(model.start, [0.2, 0.7, 0.1]);
        assert_eq!(model.var.map(|v| v[0]), [2.0, 3.0, 1.0]);
        assert_eq!(model.trans, [[0.6, 0.2, 0.2], [0.3, 0.4, 0.3], [0.1, 0.1, 0.8]]);
    }

    #[test]
    fn the_filter_follows_the_true_state() {
        let (xs, _) = sample(20_000, 11);
        let (model, _) = Hmm::fit(&[xs], 80);
        let (test, truth) = sample(4_000, 77);
        let mut belief = None;
        let mut right = 0;
        for (x, s) in test.iter().zip(&truth) {
            let b = model.filter(belief.as_ref(), x);
            let best = (0..STATES).max_by(|&i, &j| b[i].total_cmp(&b[j])).unwrap();
            right += usize::from(best == *s);
            belief = Some(b);
        }
        assert!(right as f64 / test.len() as f64 > 0.95, "{right}");
    }
}
