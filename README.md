# sortaquant

Can a small market maker still make money? A robot places paper orders on real Binance.US order books, and this repository keeps the record.

Binance.US charges makers nothing until 15 January 2027, which makes this a good time to ask. The rule for the study is in [docs/STUDY.md](docs/STUDY.md). It was written before the confirmatory data exists, and a scheduled GitHub Actions workflow collects that data from the tag `study-1` four times a day. Each session commits only its own results to the branch `results`.

## What the exploratory tape says so far

On the 99 stretches of 10 minutes recorded so far (not the confirmatory data), the plain maker with the strict queue rule made -2.39 basis points of what it traded, on 88,672 fills worth about 1,371,261 dollars of paper trading. One basis point is a hundredth of a percent. That is a loss, and it is the number the study is built to confirm or overturn. It is not a result.

[docs/EXPLORATORY.md](docs/EXPLORATORY.md) runs all five strategies, the three queue rules, three delays and both fee tables over the whole tape recorded so far, pair by pair as well, and then goes looking for mistakes that would flatter the robot: a market with a known answer, twenty fills followed by hand through the raw tape, and how often a pair's depth feed goes quiet. Every number in it is made by a command in that file.

## Commands

Install with [uv](https://docs.astral.sh/uv/) (it builds the Rust engine; you need a Rust toolchain):

    uv sync

All output below was produced by `scripts/capture_examples.sh`, and a test fails if this file and that output disagree.

### record

Saves both public streams as gzip files, one per venue and hour. No keys, no orders.

```
$ sortaquant record --out tape --minutes 0.5 && find tape -name '*.gz' | sort
recording to tape (Ctrl-C to stop)
tape/binance_com/20261226/03-1798256994.jsonl.gz
tape/binance_us/20261226/03-1798256994.jsonl.gz
```

### replay

Runs recorded files through one configuration and writes a session file.

```
$ sortaquant replay --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --code-hash HASH --out replay.json
wrote replay.json
36 pairs over 0.5 minutes: 28 maker fills, 1 unwind fills
net -0.13 in quote money after fees and unwinding, -2.88 basis points of 442 traded
```

### live

Reads both streams, runs every configuration the engine can build on paper at once, and writes one run file. At the end it replays the frames it saved, in a temporary folder, through each configuration and compares the result with what it wrote live. The frames are then deleted. The command fails if they differ.

```
$ sortaquant live --minutes 10 --code-hash HASH --out results/run.json
  1.0 min  frames us=13753 com=23959
  2.0 min  frames us=22845 com=42246
  3.0 min  frames us=36388 com=68738
  4.0 min  frames us=44737 com=84946
  5.0 min  frames us=63471 com=122072
  6.0 min  frames us=131233 com=235407
  7.0 min  frames us=179974 com=312522
  8.0 min  frames us=213576 com=373402
  9.0 min  frames us=237287 com=417091
 10.0 min  frames us=266387 com=472749
wrote results/run.json
configurations run 30, skipped 0, frames {'us': 266387, 'com': 472749}
replay from the saved frames gave the same session files
```

### study

Reads run files from a checkout of the `results` branch and prints the answer under the rule. This run was ten minutes long, so the rule drops it (a session counts only if it lasted at least 45 minutes).

```
$ sortaquant study --results results_branch
sessions counted 0 of 1, dropped: {'too short': 1}
days 0

Can't tell. No session that counts has been recorded yet.
```

`sortaquant add` and `sortaquant final` are what the workflow uses to place a run file and to write the verdict once, after 15 January.

## Layout

| Path | What it is |
| --- | --- |
| `engine/` | The Rust engine. No clock, no network, no files. |
| `py/`, `python/sortaquant/` | Python package: replay, the live runner, statistics, the rule, the command line. |
| `web/` | WebAssembly bindings. |
| `site/` | The page: the engine in the visitor's browser on the live stream, and the record. See `site/README.md`. |
| `schema/` | JSON Schema of the session file and `index.json`, generated from the Rust types. |
| `docs/` | The study rule, the coverage, power and exploratory numbers it quotes, `EXPLORATORY.md`, and the brain's trial log and results. |
| `scripts/` | Checks, the scheduled session (`forward.sh`), publishing to `results`, and the scripts that make the numbers in `docs/`. |
| `.github/workflows/forward.yml` | The schedule. Pinned actions, contents write permission only, no secrets, no manual trigger. |

## Checks

`scripts/check.sh` runs formatting, clippy, the Rust tests, the wasm build, ruff, mypy in strict mode and the Python tests. The raw tape is not published, so tests use a generated tape.

## What is in the record and what is not

The `results` branch holds fills, quotes per minute, markouts and feed health. It holds no raw market data, and none is published anywhere. The code has no keys and cannot place an order.
