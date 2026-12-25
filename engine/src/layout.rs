//! Where the study's results live on the `results` branch.
//!
//! ```text
//! sessions/2027/01/05/1400.json   one session file (format sortaquant-session), named by its UTC start
//! index.json                      one entry per session file, newest last, for the page to read in one request
//! ```
//! Each scheduled run adds exactly one session file and rewrites `index.json`. Nothing else is committed there.

use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use crate::events::Ts;
use crate::result::SessionResult;

pub const STUDY_TAG: &str = "study-1";
pub const RESULTS_BRANCH: &str = "results";
pub const INDEX_PATH: &str = "index.json";
pub const INDEX_FORMAT: &str = "sortaquant-index";
pub const INDEX_VERSION: u32 = 1;

/// Days since 1970-01-01 to (year, month, day), proleptic Gregorian.
fn civil(days: i64) -> (i64, i64, i64) {
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    (yoe + era * 400 + i64::from(month <= 2), month, day)
}

/// The path of the session file for a session that started at `start_us`.
pub fn session_path(start_us: Ts) -> String {
    let secs = start_us.div_euclid(1_000_000);
    let (year, month, day) = civil(secs.div_euclid(86_400));
    let minute_of_day = secs.rem_euclid(86_400) / 60;
    format!("sessions/{year:04}/{month:02}/{day:02}/{:02}{:02}.json", minute_of_day / 60, minute_of_day % 60)
}

#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct IndexEntry {
    pub path: String,
    pub start_us: Ts,
    pub end_us: Ts,
    pub code_hash: String,
    pub config_hash: String,
    pub maker_fills: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize, JsonSchema)]
pub struct Index {
    /// Always "sortaquant-index".
    pub format: String,
    pub version: u32,
    pub sessions: Vec<IndexEntry>,
}

impl IndexEntry {
    pub fn of(result: &SessionResult) -> IndexEntry {
        IndexEntry {
            path: session_path(result.start_us),
            start_us: result.start_us,
            end_us: result.end_us,
            code_hash: result.code_hash.clone(),
            config_hash: result.config_hash.clone(),
            maker_fills: result.pairs.iter().map(|p| u64::from(p.maker_fills)).sum(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn paths_follow_the_utc_start_time() {
        assert_eq!(session_path(0), "sessions/1970/01/01/0000.json");
        // 2026-12-25 10:22:29 UTC
        assert_eq!(session_path(1_798_194_149_000_000), "sessions/2026/12/25/1022.json");
        // 2027-01-15 12:00 UTC, the day the fees change
        assert_eq!(session_path(1_800_014_400_000_000), "sessions/2027/01/15/1200.json");
        // a leap day
        assert_eq!(session_path(1_709_164_800_000_000), "sessions/2024/02/29/0000.json");
    }
}
