//! Python bindings: replay, the live fleet of engines, the instrument list and the test tape.

use std::fs::File;
use std::io::{BufRead, BufReader};

use engine::events::{Event, Ts, SECOND};
use engine::instrument::Instruments;
use engine::{replay, tape, testtape, Config, Engine, Venue};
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

fn venue_named(name: &str) -> PyResult<Venue> {
    match name {
        "us" => Ok(Venue::Us),
        "com" => Ok(Venue::Com),
        other => Err(PyValueError::new_err(format!("unknown venue {other:?}, expected \"us\" or \"com\""))),
    }
}

/// Several engines fed the same live lines, one per configuration. A line is parsed once. Clock ticks follow
/// the rule `tape::with_ticks` uses in a replay, so a session replayed from its own lines gives the same result.
#[pyclass(unsendable)]
struct Fleet {
    engines: Vec<Engine>,
    instruments: Instruments,
    next_tick: Option<Ts>,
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
        Ok(Fleet { engines, instruments: Instruments::embedded(), next_tick: None })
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
        let ts = event.ts();
        let mut tick = *self.next_tick.get_or_insert((ts / SECOND + 1) * SECOND);
        while tick <= ts {
            for engine in &mut self.engines {
                engine.on_event(Event::Tick { ts: tick });
            }
            tick += SECOND;
        }
        self.next_tick = Some(tick);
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
    module.add_function(wrap_pyfunction!(generate_test_tape, module)?)?;
    module.add_function(wrap_pyfunction!(reason_sentences, module)?)?;
    module.add_function(wrap_pyfunction!(config_problem, module)?)?;
    module.add_function(wrap_pyfunction!(instrument_list, module)?)?;
    module.add_class::<Fleet>()?;
    Ok(())
}
