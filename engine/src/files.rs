//! Reads the recorder's files: gzip, one JSON line per message. The file the recorder is still writing ends in
//! the middle of a gzip block or of a line, so reading stops at the last complete line.

use std::collections::VecDeque;
use std::fs::File;
use std::io::{BufRead, BufReader};
use std::path::PathBuf;

use flate2::read::MultiGzDecoder;

use crate::error::{Error, Result};
use crate::tape::LineSource;

/// The lines of several files, one after the other.
pub struct Lines {
    paths: VecDeque<PathBuf>,
    open: Option<BufReader<MultiGzDecoder<File>>>,
    line: Vec<u8>,
}

/// Fails now if a file cannot be opened. Files that turn out damaged later just end where the damage starts.
pub fn lines(paths: Vec<PathBuf>) -> Result<Lines> {
    for path in &paths {
        File::open(path).map_err(|e| Error::Parse(format!("{}: {e}", path.display())))?;
    }
    Ok(Lines { paths: paths.into(), open: None, line: Vec::new() })
}

impl LineSource for Lines {
    /// A line that is not valid UTF-8 comes back empty, which the reader counts as a bad line.
    fn next_line(&mut self) -> Option<&str> {
        loop {
            let Some(reader) = self.open.as_mut() else {
                let file = File::open(self.paths.pop_front()?).ok()?;
                self.open = Some(BufReader::with_capacity(1 << 18, MultiGzDecoder::new(file)));
                continue;
            };
            self.line.clear();
            match reader.read_until(b'\n', &mut self.line) {
                Ok(_) if self.line.last() == Some(&b'\n') => {
                    self.line.pop();
                    return Some(std::str::from_utf8(&self.line).unwrap_or(""));
                }
                _ => self.open = None,
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use std::io::Write;

    use flate2::write::GzEncoder;
    use flate2::Compression;

    use super::*;

    fn collect(mut lines: Lines) -> Vec<String> {
        std::iter::from_fn(|| lines.next_line().map(str::to_string)).collect()
    }

    fn gz(text: &str) -> Vec<u8> {
        let mut encoder = GzEncoder::new(Vec::new(), Compression::default());
        encoder.write_all(text.as_bytes()).unwrap();
        encoder.finish().unwrap()
    }

    fn write(name: &str, bytes: &[u8]) -> PathBuf {
        let path = std::env::temp_dir().join(format!("sq-files-{}-{name}", std::process::id()));
        std::fs::write(&path, bytes).unwrap();
        path
    }

    #[test]
    fn files_are_read_in_order_and_joined() {
        let a = write("a.gz", &gz("one\ntwo\n"));
        let b = write("b.gz", &gz("three\n"));
        let all: Vec<String> = collect(lines(vec![a.clone(), b.clone()]).unwrap());
        assert_eq!(all, ["one", "two", "three"]);
        let _ = (std::fs::remove_file(a), std::fs::remove_file(b));
    }

    #[test]
    fn a_file_still_being_written_is_read_to_its_last_complete_line() {
        let text: String = (0..2000).map(|i| format!("line number {i} with some padding to fill blocks\n")).collect();
        let bytes = gz(&text);
        for cut in [bytes.len() / 2, bytes.len() - 3, bytes.len() - 9] {
            let path = write("cut.gz", &bytes[..cut]);
            let got: Vec<String> = collect(lines(vec![path.clone()]).unwrap());
            assert!(!got.is_empty(), "cut at {cut} gave nothing");
            assert_eq!(got.len() < 2000, cut == bytes.len() / 2);
            for (i, line) in got.iter().enumerate() {
                assert_eq!(*line, format!("line number {i} with some padding to fill blocks"));
            }
            let _ = std::fs::remove_file(path);
        }
    }

    #[test]
    fn a_last_line_without_its_newline_is_left_out() {
        let path = write("open.gz", &gz("done\nhalf a li"));
        assert_eq!(collect(lines(vec![path.clone()]).unwrap()), ["done"]);
        let _ = std::fs::remove_file(path);
    }

    #[test]
    fn a_missing_file_is_an_error_up_front() {
        assert!(lines(vec![PathBuf::from("/no/such/file.gz")]).is_err());
    }
}
