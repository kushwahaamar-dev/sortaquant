//! WebAssembly bindings: a paper session the page feeds with the public stream, line by line.

use engine::events::Event;
use engine::{Config, Engine, Venue};
use wasm_bindgen::prelude::*;

fn venue(name: &str) -> Result<Venue, JsError> {
    match name {
        "us" => Ok(Venue::Us),
        "com" => Ok(Venue::Com),
        other => Err(JsError::new(&format!("unknown venue {other:?}, expected \"us\" or \"com\""))),
    }
}

#[wasm_bindgen]
pub struct Session {
    engine: Engine,
}

#[wasm_bindgen]
impl Session {
    #[wasm_bindgen(constructor)]
    pub fn new(config_json: &str, code_hash: &str) -> Result<Session, JsError> {
        let config = Config::from_json(config_json).map_err(|e| JsError::new(&e.to_string()))?;
        let engine = Engine::new(config, code_hash).map_err(|e| JsError::new(&e.to_string()))?;
        Ok(Session { engine })
    }

    /// Feeds one message in the recorder's line format. `venue_name` is "us" or "com".
    pub fn feed_line(&mut self, venue_name: &str, line: &str) -> Result<(), JsError> {
        self.engine.feed_line(venue(venue_name)?, line).map_err(|e| JsError::new(&e.to_string()))
    }

    /// Moves the clock on. The page calls this about once a second with the time in microseconds.
    pub fn tick(&mut self, now_us: f64) {
        self.engine.on_event(Event::Tick { ts: now_us as i64 });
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
        serde_json::to_string(&self.engine.finish()).map_err(|e| JsError::new(&e.to_string()))
    }
}
