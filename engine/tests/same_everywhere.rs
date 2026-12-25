//! One tape, many ways in: replayed whole, fed line by line the way a live session is, and read back from
//! files cut in pieces. Every way gives the same bytes. Python and WebAssembly are held to the same bytes
//! by the golden hash.

use std::io::Write;
use std::path::PathBuf;

use engine::events::Event;
use engine::tape::owned;
use engine::testtape::generate;
use engine::{files, replay, to_json, Config, Engine, Venue};
use flate2::write::GzEncoder;
use flate2::Compression;

const SYMBOLS: [&str; 3] = ["BTCUSD", "ETHUSDT", "USDCUSD"];
const CONFIGS: [&str; 4] = [
    "{}",
    r#"{"queue_rule": "touch", "strategy": "calm", "calm_max_range_bp": 0.5}"#,
    r#"{"queue_rule": "pro_rata", "strategy": "coin", "seed": 9, "fees": "january2027"}"#,
    r#"{"latency_us": 350000, "stale_after_us": 500000}"#,
];

fn micros(line: &str) -> i64 {
    let digits: String = line.chars().skip_while(|c| !c.is_ascii_digit()).take_while(char::is_ascii_digit).collect();
    digits.parse::<i64>().unwrap() / 1000
}

#[test]
fn feeding_line_by_line_gives_the_bytes_of_a_replay() {
    for (n, config) in CONFIGS.iter().enumerate() {
        let tape = generate(&SYMBOLS, 800, n as u64 + 1);
        let replayed =
            replay(config, "t", vec![(Venue::Us, owned(tape.us.clone())), (Venue::Com, owned(tape.com.clone()))])
                .unwrap();
        let mut lines: Vec<(Venue, &String)> =
            tape.us.iter().map(|l| (Venue::Us, l)).chain(tape.com.iter().map(|l| (Venue::Com, l))).collect();
        lines.sort_by_key(|(_, line)| micros(line));
        for with_ticks in [false, true] {
            let mut engine = Engine::new(Config::from_json(config).unwrap(), "t").unwrap();
            for (venue, line) in &lines {
                if with_ticks {
                    engine.on_event(Event::Tick { ts: micros(line) });
                }
                engine.feed_line(*venue, line).unwrap();
            }
            assert_eq!(to_json(&engine.finish()).unwrap(), replayed, "config {config}, ticks {with_ticks}");
        }
    }
}

fn gzip(lines: &[String]) -> Vec<u8> {
    let mut encoder = GzEncoder::new(Vec::new(), Compression::fast());
    for line in lines {
        writeln!(encoder, "{line}").unwrap();
    }
    encoder.finish().unwrap()
}

fn write_pieces(name: &str, lines: &[String], pieces: usize) -> Vec<PathBuf> {
    let size = lines.len().div_ceil(pieces);
    lines
        .chunks(size)
        .enumerate()
        .map(|(i, chunk)| {
            let path = std::env::temp_dir().join(format!("sq-same-{}-{name}-{i}.gz", std::process::id()));
            std::fs::write(&path, gzip(chunk)).unwrap();
            path
        })
        .collect()
}

#[test]
fn a_tape_cut_into_files_anywhere_gives_the_same_bytes() {
    let tape = generate(&SYMBOLS, 800, 11);
    let config = r#"{"queue_rule": "pro_rata"}"#;
    let whole =
        replay(config, "t", vec![(Venue::Us, owned(tape.us.clone())), (Venue::Com, owned(tape.com.clone()))]).unwrap();
    for pieces in [1, 2, 5, 13] {
        let us = write_pieces("us", &tape.us, pieces);
        let com = write_pieces("com", &tape.com, pieces);
        let sources =
            vec![(Venue::Us, files::lines(us.clone()).unwrap()), (Venue::Com, files::lines(com.clone()).unwrap())];
        assert_eq!(replay(config, "t", sources).unwrap(), whole, "{pieces} pieces");
        for path in us.into_iter().chain(com) {
            let _ = std::fs::remove_file(path);
        }
    }
}

#[test]
fn a_session_replayed_from_its_own_raw_lines_gives_the_same_fill_log() {
    // What a live session saw is exactly the lines it was fed. Feeding them again without the page's clock calls,
    // which came at slightly different times, must reproduce every fill.
    let tape = generate(&SYMBOLS, 1500, 21);
    let mut lines: Vec<(Venue, String)> = tape
        .us
        .iter()
        .map(|l| (Venue::Us, l.clone()))
        .chain(tape.com.iter().map(|l| (Venue::Com, l.clone())))
        .collect();
    lines.sort_by_key(|(_, line)| micros(line));
    let live = |ticks: bool| {
        let mut engine = Engine::new(Config::default(), "t").unwrap();
        for (venue, line) in &lines {
            if ticks {
                engine.on_event(Event::Tick { ts: micros(line) + 37 });
            }
            engine.feed_line(*venue, line).unwrap();
        }
        engine.finish()
    };
    let (a, b) = (live(true), live(false));
    assert!(a.fills.len() > 50);
    assert_eq!(serde_json::to_string(&a.fills).unwrap(), serde_json::to_string(&b.fills).unwrap());
}
