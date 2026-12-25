# sortaquant

Can a small market maker still make money? A robot trades with paper money on Binance.US order books while this repository records every fill.

This branch (`study`) is being rebuilt. What exists so far is the contract: the input events, the instrument data, the configuration, the strategy trait, the session file format and the layout of the `results` branch. The `plain` strategy with the strict queue rule is the only strategy that runs. The other strategies and queue rules are named in the code and refuse to start.

## Layout

| Path | What it is |
| --- | --- |
| `engine/` | The Rust engine. No clock, no network, no files. |
| `py/`, `python/` | Python package (PyO3, built with maturin). Replay and command line. |
| `web/` | WebAssembly bindings for the web page. |
| `schema/` | JSON Schema of the session file and of `index.json`, generated from the Rust types. |
| `examples/` | One session file from real tape. |
| `old/` | The earlier Python regime and feature code, kept only as a reference. To be deleted. |

## Checks

`scripts/check.sh` runs formatting, clippy, the Rust tests, the wasm build, ruff, mypy in strict mode and the Python tests.

The raw tape is not published, so tests in this repository use a generated tape. A short real fixture is kept outside the repository; `scripts/make_fixture.py` cuts one from a recorded tape and `scripts/make_example.sh` turns it into `examples/session-1.example.json`.
