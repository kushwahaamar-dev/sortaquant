//! WebAssembly bindings: the same few functions as the Python package, and a live session the page feeds
//! with the public stream, line by line.

use engine::tape::owned;
use engine::{Config, Engine, Venue};
use wasm_bindgen::prelude::*;

fn venue(name: &str) -> Result<Venue, JsError> {
    match name {
        "us" => Ok(Venue::Us),
        "com" => Ok(Venue::Com),
        other => Err(JsError::new(&format!("unknown venue {other:?}, expected \"us\" or \"com\""))),
    }
}

fn js(error: impl std::fmt::Display) -> JsError {
    JsError::new(&error.to_string())
}

/// Replays recorded lines and returns the session file as JSON. Gives the same bytes as the Python package.
#[wasm_bindgen]
pub fn replay_lines(config_json: &str, code_hash: &str, us: Vec<String>, com: Vec<String>) -> Result<String, JsError> {
    engine::replay(config_json, code_hash, vec![(Venue::Us, owned(us)), (Venue::Com, owned(com))]).map_err(js)
}

/// A made-up tape in the recorder's format, as JSON: `{"us": [...], "com": [...]}`.
#[wasm_bindgen]
pub fn generate_test_tape(symbols: Vec<String>, steps: u32, seed: u64) -> Result<String, JsError> {
    let names: Vec<&str> = symbols.iter().map(String::as_str).collect();
    let tape = engine::testtape::generate(&names, steps, seed);
    serde_json::to_string(&serde_json::json!({"us": tape.us, "com": tape.com})).map_err(js)
}

/// Every reason code with its plain sentence, as JSON: `[[code, sentence], ...]`.
#[wasm_bindgen]
pub fn reason_sentences() -> Result<String, JsError> {
    let all: Vec<(String, &str)> =
        engine::reason::Reason::ALL.iter().map(|r| (format!("{r:?}"), r.sentence())).collect();
    serde_json::to_string(&all).map_err(js)
}

#[wasm_bindgen]
pub struct Session {
    engine: Engine,
}

#[wasm_bindgen]
impl Session {
    #[wasm_bindgen(constructor)]
    pub fn new(config_json: &str, code_hash: &str) -> Result<Session, JsError> {
        let config = Config::from_json(config_json).map_err(js)?;
        Ok(Session { engine: Engine::new(config, code_hash).map_err(js)? })
    }

    /// Feeds one message in the recorder's line format. `venue_name` is "us" or "com".
    pub fn feed_line(&mut self, venue_name: &str, line: &str) -> Result<(), JsError> {
        self.engine.feed_line(venue(venue_name)?, line).map_err(js)
    }

    /// Moves the clock on. The page calls this about once a second with the time in microseconds.
    pub fn tick(&mut self, now_us: f64) {
        self.engine.on_event(engine::events::Event::Tick { ts: now_us as i64 });
    }

    /// What the robot is doing right now, as JSON, or "null" before the first message.
    pub fn snapshot(&self) -> Result<String, JsError> {
        serde_json::to_string(&self.engine.snapshot()).map_err(|e| JsError::new(&e.to_string()))
    }

    /// Fill rows from index `from` on, as JSON. Markouts of recent rows fill in over five minutes.
    pub fn fills_from(&self, from: usize) -> Result<String, JsError> {
        serde_json::to_string(self.engine.fills_from(from)).map_err(|e| JsError::new(&e.to_string()))
    }

    /// Ends the session and returns the session file as JSON.
    pub fn finish(self) -> Result<String, JsError> {
        engine::to_json(&self.engine.finish()).map_err(js)
    }
}
