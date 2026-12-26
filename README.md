# sortaquant

Can a small market maker still make money? A robot places paper orders on real Binance.US order books, and this repository keeps the record.

Binance.US charges makers nothing until 15 January 2027, which makes this a good time to ask. The rule for the study is in [docs/STUDY.md](docs/STUDY.md). It was written before the confirmatory data exists, and a scheduled GitHub Actions workflow collects that data from the tag `study-1` four times a day. Each session commits only its own results to the branch `results`.

## What the exploratory tape says so far

On the 123 stretches of 10 minutes recorded so far (not the confirmatory data), the plain maker with the strict queue rule made -2.44 basis points of what it traded, on 49,362 fills worth about 742,665 dollars of paper trading. One basis point is a hundredth of a percent. That is a loss, and it is the number the study is built to confirm or overturn. It is not a result.

The robot is slow and naive. On the recorded tape the prices it sees are about 85 ms old when they arrive, and its orders take another 100 ms, so the number is about a maker like that and says nothing about a fast one. It is also mostly Bitcoin: 70% of the fills were in the two Bitcoin pairs, which are one market quoted two ways, and without them the figure is -3.35 bp. The 49,362 fills are 28,554 bursts, because one trade can fill an order in several pieces.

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
tape/binance_com/20261226/07-1798270412.jsonl.gz
tape/binance_us/20261226/07-1798270412.jsonl.gz
```

### replay

Runs recorded files through one configuration and writes a session file.

```
$ sortaquant replay --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --code-hash HASH --out replay.json
wrote replay.json
36 pairs over 0.5 minutes: 14 maker fills, 5 unwind fills
net -0.07 in quote money after fees and unwinding, -3.37 basis points of 219 traded
```

### live

Reads both streams, runs every configuration the engine can build on paper at once, and writes one run file. At the end it replays the frames it saved, in a temporary folder, through each configuration and compares the result with what it wrote live. The frames are then deleted. The command fails if they differ.

```
$ sortaquant live --minutes 10 --code-hash HASH --out results/run.json
  1.0 min  frames us=6352 com=10312
  2.0 min  frames us=16790 com=28965
  3.0 min  frames us=26437 com=46756
  4.0 min  frames us=33258 com=58075
  5.0 min  frames us=41858 com=73834
  6.0 min  frames us=49200 com=87644
  7.0 min  frames us=55994 com=99012
  8.0 min  frames us=60995 com=106231
  9.0 min  frames us=66761 com=114889
 10.0 min  frames us=72380 com=123442
wrote results/run.json (0.8 MB)
configurations run 30, skipped 0, frames {'us': 72380, 'com': 123442}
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
