//! Replays recorder files and prints how long it took: `replay <config.json> <us files> -- <com files>`.

use std::path::PathBuf;
use std::time::Instant;

use engine::{files, replay, Venue};

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let config = std::fs::read_to_string(&args[0]).expect("config file");
    let split = args.iter().position(|a| a == "--").expect("a -- between the two lists");
    let paths = |names: &[String]| files::lines(names.iter().map(PathBuf::from).collect()).expect("readable files");
    let sources = vec![(Venue::Us, paths(&args[1..split])), (Venue::Com, paths(&args[split + 1..]))];
    let started = Instant::now();
    let json = replay(&config, "bench", sources).expect("replay");
    let seconds = started.elapsed().as_secs_f64();
    let result: engine::SessionResult = serde_json::from_str(&json).expect("session");
    let lines: u64 = result.feed.iter().map(|f| f.messages).sum();
    println!(
        "{lines} messages, {} fills, {seconds:.2} s, {:.0} messages/s",
        result.fills.len(),
        lines as f64 / seconds
    );
}
