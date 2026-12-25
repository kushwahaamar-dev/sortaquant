//! Python bindings: replay, the live fleet of engines, the instrument list and the test tape.

use std::path::PathBuf;

use engine::brain::regime::Params;
use engine::instrument::Instruments;
use engine::{brain, files, replay, tape, tape::owned, testtape, Config, Engine, Venue};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

fn lines_of(paths: Vec<String>) -> PyResult<files::Lines> {
    files::lines(paths.into_iter().map(PathBuf::from).collect()).map_err(|e| PyValueError::new_err(e.to_string()))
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
    let sources = vec![(Venue::Us, lines_of(us)?), (Venue::Com, lines_of(com)?)];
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
    py.detach(|| replay(config_json, code_hash, vec![(Venue::Us, owned(us)), (Venue::Com, owned(com))]))
        .map_err(|e| PyValueError::new_err(e.to_string()))
}

/// Fits the brain on Binance.US files and returns the parameters as JSON. Lines received in
/// `[from_us, to_us)` microseconds are used.
#[pyfunction]
fn brain_fit_files(py: Python<'_>, us: Vec<String>, from_us: i64, to_us: i64, commit: &str) -> PyResult<String> {
    let lines = lines_of(us)?;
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
    let lines = lines_of(us)?;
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

fn venue_named(name: &str) -> PyResult<Venue> {
    match name {
        "us" => Ok(Venue::Us),
        "com" => Ok(Venue::Com),
        other => Err(PyValueError::new_err(format!("unknown venue {other:?}, expected \"us\" or \"com\""))),
    }
}

/// Several engines fed the same live lines, one per configuration. A line is parsed once. Each engine keeps its own
/// clock, so a session replayed from its own lines gives the same result.
#[pyclass(unsendable)]
struct Fleet {
    engines: Vec<Engine>,
    instruments: Instruments,
}

#[pymethods]
impl Fleet {
    #[new]
    fn new(configs: Vec<String>, code_hash: &str) -> PyResult<Fleet> {
        let engines = configs
            .iter()
            .map(|text| Engine::new(Config::from_json(text)?, code_hash))
            .collect::<engine::Result<Vec<_>>>()
            .map_err(|e| PyValueError::new_err(e.to_string()))?;
        Ok(Fleet { engines, instruments: Instruments::embedded() })
    }

    /// Feeds one recorder-format line. Returns False when the line could not be read.
    fn feed_line(&mut self, venue_name: &str, line: &str) -> PyResult<bool> {
        let venue = venue_named(venue_name)?;
        let event = match tape::parse_line(venue, line, &self.instruments) {
            Ok(Some(event)) => event,
            Ok(None) => return Ok(true),
            Err(_) => {
                self.engines.iter_mut().for_each(Engine::note_bad_line);
                return Ok(false);
            }
        };
        for engine in &mut self.engines {
            engine.on_event(event.clone());
        }
        Ok(true)
    }

    /// Ends every session and returns the session files as JSON, in the order the configurations were given.
    fn finish(&mut self) -> PyResult<Vec<String>> {
        std::mem::take(&mut self.engines)
            .into_iter()
            .map(|engine| {
                serde_json::to_string_pretty(&engine.finish()).map_err(|e| PyValueError::new_err(e.to_string()))
            })
            .collect()
    }
}

/// None when the configuration can run, otherwise the reason it cannot (a strategy or rule not built yet, or a bad value).
#[pyfunction]
fn config_problem(config_json: &str) -> Option<String> {
    Config::from_json(config_json).and_then(|config| Engine::new(config, "check")).err().map(|e| e.to_string())
}

/// Symbol, leading Binance.com symbol and fee class of every pair, in the engine's own order.
#[pyfunction]
fn instrument_list() -> Vec<(String, Option<String>, String)> {
    Instruments::embedded()
        .list
        .into_iter()
        .map(|x| (x.symbol, x.leader, format!("{:?}", x.fee_class).to_lowercase()))
        .collect()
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
    module.add_function(wrap_pyfunction!(config_problem, module)?)?;
    module.add_function(wrap_pyfunction!(instrument_list, module)?)?;
    module.add_class::<Fleet>()?;
    Ok(())
}
