//! Python bindings: the engine's replay and its test tape, nothing else.

use std::fs::File;
use std::io::{BufRead, BufReader};

use engine::{replay, testtape, Venue};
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
    module.add_function(wrap_pyfunction!(generate_test_tape, module)?)?;
    module.add_function(wrap_pyfunction!(reason_sentences, module)?)?;
    Ok(())
}
