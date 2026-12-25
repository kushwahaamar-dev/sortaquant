//! `exp` and `ln` built from addition, multiplication and division only, so a native build and a WebAssembly build
//! produce the same bits. The platform's own versions are allowed to differ in the last place.

const LN2: f64 = std::f64::consts::LN_2;

/// e^x, to about 1e-15 relative, for |x| below 700. Beyond that it returns 0 or a huge number.
pub fn exp(x: f64) -> f64 {
    if x < -700.0 {
        return 0.0;
    }
    let x = x.min(700.0);
    let k = (x / LN2 + if x >= 0.0 { 0.5 } else { -0.5 }) as i64;
    let r = x - (k as f64) * LN2;
    let mut term = 1.0;
    let mut sum = 1.0;
    for n in 1..=16 {
        term = term * r / f64::from(n);
        sum += term;
    }
    sum * f64::from_bits(((k + 1023) as u64) << 52)
}

/// ln(x) for positive finite x, to about 1e-15.
pub fn ln(x: f64) -> f64 {
    debug_assert!(x > 0.0 && x.is_finite());
    let bits = x.to_bits();
    let mut e = ((bits >> 52) & 0x7ff) as i64 - 1023;
    let mut m = f64::from_bits((bits & 0x000f_ffff_ffff_ffff) | (1023u64 << 52));
    if m > std::f64::consts::SQRT_2 {
        m *= 0.5;
        e += 1;
    }
    let s = (m - 1.0) / (m + 1.0);
    let s2 = s * s;
    let mut term = s;
    let mut sum = 0.0;
    for n in 0..12 {
        sum += term / f64::from(2 * n + 1);
        term *= s2;
    }
    2.0 * sum + (e as f64) * LN2
}

/// ln of the gamma function for x of at least 0.5.
pub fn ln_gamma(x: f64) -> f64 {
    let mut shift = 0.0;
    let mut x = x;
    while x < 15.0 {
        shift += ln(x);
        x += 1.0;
    }
    let inv = 1.0 / x;
    let inv2 = inv * inv;
    let series = inv * (1.0 / 12.0 - inv2 * (1.0 / 360.0 - inv2 * (1.0 / 1260.0 - inv2 * (1.0 / 1680.0))));
    (x - 0.5) * ln(x) - x + 0.5 * ln(2.0 * std::f64::consts::PI) + series - shift
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exp_and_ln_match_the_platform_versions() {
        for i in -2000..2000 {
            let x = f64::from(i) * 0.013;
            let want = x.exp();
            assert!((exp(x) - want).abs() <= 1e-13 * want, "exp({x})");
        }
        for i in 1..4000 {
            let x = f64::from(i) * 0.37;
            assert!((ln(x) - x.ln()).abs() <= 1e-13 * x.ln().abs().max(1.0), "ln({x})");
        }
        assert!((ln(1e-300) - 1e-300f64.ln()).abs() < 1e-10);
        assert_eq!(exp(-800.0), 0.0);
    }

    #[test]
    fn ln_gamma_matches_known_values() {
        assert!(ln_gamma(1.0).abs() < 1e-12);
        assert!(ln_gamma(2.0).abs() < 1e-12);
        assert!((ln_gamma(5.0) - 24f64.ln()).abs() < 1e-12);
        assert!((ln_gamma(0.5) - std::f64::consts::PI.sqrt().ln()).abs() < 1e-12);
        assert!((ln_gamma(20.5) - 40.831_500_974_530_8).abs() < 1e-10);
    }
}
