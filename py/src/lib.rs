//! Python bindings: the engine's replay and its test tape, nothing else.

use std::fs::File;
use std::io::{BufRead, BufReader};

use engine::brain::regime::Params;
use engine::{brain, replay, testtape, Venue};
use flate2::read::MultiGzDecoder;
use pyo3::exceptions::{PyIOError, PyValueError};
use pyo3::prelude::*;

type Lines = Box<dyn Iterator<Item = String> + Send>;

/// Lines of gzip files in order. A file that ends in the middle (the recorder is still writing it) just ends there.
fn lines_of(paths: &[String]) -> PyResult<Lines> {
    let mut readers = Vec::new();
    for path in paths {
        let file = File::open(path).map_err(|e| PyIOError::new_err(format!("{path}: {e}")))?;
        readers.push(BufReader::new(MultiGzDecoder::new(file)));
    }
    Ok(Box::new(readers.into_iter().flat_map(|reader| reader.lines().map_while(Result::ok))))
}

/// Replays recorded files (gzip, one JSON line per message) and returns the session file as JSON.
#[pyfunction]
fn replay_files(
    py: Python<'_>,
    config_json: &str,
    code_hash: &str,
    us: Vec<String>,
    com: Vec<String>,
) -> PyResult<String> {
    let sources = vec![(Venue::Us, lines_of(&us)?), (Venue::Com, lines_of(&com)?)];
    py.detach(|| replay(config_json, code_hash, sources)).map_err(|e| PyValueError::new_err(e.to_string()))
}

#[pyfunction]
fn replay_lines(
    py: Python<'_>,
    config_json: &str,
    code_hash: &str,
    us: Vec<String>,
    com: Vec<String>,
) -> PyResult<String> {
    py.detach(|| replay(config_json, code_hash, vec![(Venue::Us, us.into_iter()), (Venue::Com, com.into_iter())]))
        .map_err(|e| PyValueError::new_err(e.to_string()))
}

/// Fits the brain on Binance.US files and returns the parameters as JSON. Lines received in
/// `[from_us, to_us)` microseconds are used.
#[pyfunction]
fn brain_fit_files(py: Python<'_>, us: Vec<String>, from_us: i64, to_us: i64, commit: &str) -> PyResult<String> {
    let lines = lines_of(&us)?;
    let params = py
        .detach(|| brain::study::fit(lines, from_us, to_us, commit))
        .map_err(|e| PyValueError::new_err(e.to_string()))?;
    serde_json::to_string_pretty(&params).map_err(|e| PyValueError::new_err(e.to_string()))
}

/// What the brain's signals did each warm second: the pair of every row, and the rows. A row holds
/// end of second (s), mid, return (bp), ten-second volatility (bp), spread (bp), flow, standardised return,
/// change-point mass, alarm started (0 or 1), seconds since the alarm, and the three state probabilities.
#[pyfunction]
fn brain_trace_files(
    py: Python<'_>,
    params_json: &str,
    us: Vec<String>,
    from_us: i64,
    to_us: i64,
) -> PyResult<(Vec<String>, Vec<Vec<f64>>)> {
    let params: Params = serde_json::from_str(params_json).map_err(|e| PyValueError::new_err(e.to_string()))?;
    let lines = lines_of(&us)?;
    let rows = py.detach(|| brain::study::trace(lines, from_us, to_us, &params));
    let symbols = rows.iter().map(|r| r.symbol.clone()).collect();
    let table = rows
        .iter()
        .map(|r| {
            let (s, g) = (&r.second, &r.signals);
            vec![
                s.end as f64 / 1e6,
                s.mid,
                s.ret_bp,
                s.rv10_bp,
                s.spread_bp,
                s.tox,
                g.z,
                g.cp_mass,
                f64::from(u8::from(g.alarm_started)),
                f64::from(g.since_alarm.min(1_000_000)),
                g.belief[0],
                g.belief[1],
                g.belief[2],
            ]
        })
        .collect();
    Ok((symbols, table))
}

/// The change-point checks on synthetic returns: alarm starts per calm hour, and the share of 8, 6 and 4
/// standard deviation steps followed by an alarm within three seconds.
#[pyfunction]
fn brain_synthetic_checks(py: Python<'_>, seed: u64) -> (f64, Vec<(f64, f64)>) {
    py.detach(|| {
        let calm = brain::study::synthetic_calm_alarms(20, seed);
        let jumps = [8.0, 6.0, 4.0].map(|size| (size, brain::study::synthetic_jump_reaction(size, 400, seed + 1)));
        (calm, jumps.to_vec())
    })
}

/// A made-up tape in the recorder's format, as (Binance.US lines, Binance.com lines).
#[pyfunction]
fn generate_test_tape(symbols: Vec<String>, steps: u32, seed: u64) -> (Vec<String>, Vec<String>) {
    let names: Vec<&str> = symbols.iter().map(String::as_str).collect();
    let tape = testtape::generate(&names, steps, seed);
    (tape.us, tape.com)
}

/// Every reason code with its plain sentence.
#[pyfunction]
fn reason_sentences() -> Vec<(String, String)> {
    engine::reason::Reason::ALL.iter().map(|r| (format!("{r:?}"), r.sentence().to_string())).collect()
}

#[pymodule]
fn _engine(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(replay_files, module)?)?;
    module.add_function(wrap_pyfunction!(replay_lines, module)?)?;
    module.add_function(wrap_pyfunction!(brain_fit_files, module)?)?;
    module.add_function(wrap_pyfunction!(brain_trace_files, module)?)?;
    module.add_function(wrap_pyfunction!(brain_synthetic_checks, module)?)?;
    module.add_function(wrap_pyfunction!(generate_test_tape, module)?)?;
    module.add_function(wrap_pyfunction!(reason_sentences, module)?)?;
    Ok(())
}
