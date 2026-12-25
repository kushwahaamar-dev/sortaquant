//! Prices and quantities as exact integers with eight decimals, the way the exchange sends them.

use std::fmt;

use schemars::JsonSchema;
use serde::{Deserialize, Deserializer, Serialize, Serializer};

use crate::error::{Error, Result};

pub const SCALE: i64 = 100_000_000;
const DECIMALS: usize = 8;

/// A decimal number stored in units of 1e-8.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, PartialOrd, Ord, Hash, JsonSchema)]
#[schemars(with = "String", extend("pattern" = r"^-?[0-9]+(\.[0-9]+)?$"))]
pub struct Fx(pub i64);

impl Fx {
    pub const ZERO: Fx = Fx(0);

    pub fn parse(text: &str) -> Result<Fx> {
        let bad = || Error::Parse(format!("not a decimal number: {text:?}"));
        let (negative, digits) = match text.strip_prefix('-') {
            Some(rest) => (true, rest),
            None => (false, text),
        };
        let (whole, frac) = digits.split_once('.').unwrap_or((digits, ""));
        if whole.is_empty() && frac.is_empty() {
            return Err(bad());
        }
        let whole: i64 = if whole.is_empty() { 0 } else { whole.parse().map_err(|_| bad())? };
        let mut units = 0i64;
        let mut seen = 0;
        for byte in frac.bytes() {
            if !byte.is_ascii_digit() {
                return Err(bad());
            }
            if seen < DECIMALS {
                units = units * 10 + i64::from(byte - b'0');
                seen += 1;
            }
        }
        for _ in seen..DECIMALS {
            units *= 10;
        }
        let total = whole.checked_mul(SCALE).and_then(|w| w.checked_add(units)).ok_or_else(bad)?;
        Ok(Fx(if negative { -total } else { total }))
    }

    pub fn abs(self) -> Fx {
        Fx(self.0.abs())
    }

    /// The exact product in units of 1e-16.
    pub fn times(self, other: Fx) -> i128 {
        i128::from(self.0) * i128::from(other.0)
    }

    pub fn to_f64(self) -> f64 {
        self.0 as f64 / SCALE as f64
    }

    pub fn round_down_to(self, step: Fx) -> Fx {
        Fx(self.0 - self.0.rem_euclid(step.0))
    }
}

impl fmt::Display for Fx {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&decimal(i128::from(self.0), DECIMALS))
    }
}

impl std::ops::Add for Fx {
    type Output = Fx;
    fn add(self, rhs: Fx) -> Fx {
        Fx(self.0 + rhs.0)
    }
}

impl std::ops::Sub for Fx {
    type Output = Fx;
    fn sub(self, rhs: Fx) -> Fx {
        Fx(self.0 - rhs.0)
    }
}

impl std::ops::Neg for Fx {
    type Output = Fx;
    fn neg(self) -> Fx {
        Fx(-self.0)
    }
}

/// Writes `value` in units of 10^-decimals as a decimal string without trailing zeros.
pub fn decimal(value: i128, decimals: usize) -> String {
    let sign = if value < 0 { "-" } else { "" };
    let digits = value.unsigned_abs().to_string();
    let padded = format!("{digits:0>width$}", width = decimals + 1);
    let (whole, frac) = padded.split_at(padded.len() - decimals);
    let frac = frac.trim_end_matches('0');
    if frac.is_empty() {
        format!("{sign}{whole}")
    } else {
        format!("{sign}{whole}.{frac}")
    }
}

impl Serialize for Fx {
    fn serialize<S: Serializer>(&self, serializer: S) -> std::result::Result<S::Ok, S::Error> {
        serializer.collect_str(self)
    }
}

impl<'de> Deserialize<'de> for Fx {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> std::result::Result<Fx, D::Error> {
        let text = String::deserialize(deserializer)?;
        Fx::parse(&text).map_err(serde::de::Error::custom)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_exchange_strings() {
        assert_eq!(Fx::parse("50437.89000000").unwrap(), Fx(5_043_789_000_000));
        assert_eq!(Fx::parse("0.00037").unwrap(), Fx(37_000));
        assert_eq!(Fx::parse("-1.5").unwrap(), Fx(-150_000_000));
        assert_eq!(Fx::parse("12").unwrap(), Fx(1_200_000_000));
        assert!(Fx::parse("1.2x").is_err());
        assert!(Fx::parse("").is_err());
    }

    #[test]
    fn prints_without_trailing_zeros() {
        assert_eq!(Fx(5_043_789_000_000).to_string(), "50437.89");
        assert_eq!(Fx(1).to_string(), "0.00000001");
        assert_eq!(Fx(-150_000_000).to_string(), "-1.5");
        assert_eq!(Fx(0).to_string(), "0");
        assert_eq!(decimal(-5, 16), "-0.0000000000000005");
    }

    #[test]
    fn rounds_down_to_a_step() {
        assert_eq!(Fx(1_234_567).round_down_to(Fx(1000)), Fx(1_234_000));
        assert_eq!(Fx(-1).round_down_to(Fx(1000)), Fx(-1000));
    }
}
