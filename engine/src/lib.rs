//! The sortaquant engine: a simulated exchange and a paper market maker, with no clock, network or files inside.
//! The same crate runs under Python (study and command line), WebAssembly (the web page) and the live runner.

pub mod book;
pub mod brain;
pub mod config;
pub mod controls;
pub mod engine;
pub mod error;
pub mod events;
#[cfg(not(target_arch = "wasm32"))]
pub mod files;
pub mod fixed;
pub mod instrument;
pub mod layout;
pub mod leader;
pub mod math;
pub mod reason;
pub mod result;
pub mod strategy;
pub mod tape;
pub mod testtape;

pub use config::Config;
pub use engine::Engine;
pub use error::{Error, Result};
pub use events::{Event, Venue};
pub use result::SessionResult;

/// The session file as written to disk and handed to Python and the page. One function, so every caller gets the same bytes.
pub fn to_json(result: &SessionResult) -> Result<String> {
    serde_json::to_string_pretty(result).map_err(|e| Error::Parse(e.to_string()))
}

/// Replays recorded lines from several venues, each in receive order, and returns the session file as JSON.
pub fn replay<S: tape::LineSource>(config_json: &str, code_hash: &str, sources: Vec<(Venue, S)>) -> Result<String> {
    let mut engine = Engine::new(Config::from_json(config_json)?, code_hash)?;
    let instruments = instrument::Instruments::embedded();
    for item in tape::merge(sources, &instruments) {
        match item {
            Ok(event) => engine.on_event(event),
            Err(_) => engine.note_bad_line(),
        }
    }
    to_json(&engine.finish())
}
