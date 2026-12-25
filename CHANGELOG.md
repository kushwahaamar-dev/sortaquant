# Changelog

## 0.2.0 (in progress, branch `study`)

- The Rust engine replaces the Python engine. The contract (events, instruments, configuration, strategy trait, session format, results layout) is in place; only the `plain` strategy with the strict queue rule runs.
- The slow brain (a language-model risk layer) was never connected to anything and is removed.
- The static "Gate 1" table, the hand-typed edge claims, the Sharpe ratios and the `audit` command are removed.
- The queue rules `touch` and `pro_rata` run next to `strict`, and the strategies `calm` and `coin` next to `plain`. A new order that would trade on arrival is turned away (orders are post-only). A lost feed cancels every order and forgets the book.
- The engine's clock now comes from the times on the events, so a replay, a live session and a tape cut into pieces give the same bytes. Stale feeds and finished unwinds ask the strategy again at once.
- A book message that arrives just before the trade it shows no longer counts that trade twice in the queue.
- The study: `docs/STUDY.md` holds the rule, `python/sortaquant/rule.py` the same values in code, and a test compares the numbers the document quotes with the files they come from.
- Statistics in `stats.py`: ratio-of-sums intervals with days as the unit, paired comparisons, Holm's correction. Coverage is tested by simulation at 5, 10 and 21 days.
- Commands `record`, `replay`, `live`, `study`, `add` and `final`. The live runner runs every configuration the engine can build at once and replays its own saved frames at the end to check the result.
- `.github/workflows/forward.yml` and `scripts/forward.sh`: four sessions a day from the tag `study-1`, committed to the branch `results`, ending at the fee change on 15 January 2027.

## The page
- `site/`: a static page that runs the engine (WebAssembly) in the visitor's browser on Binance.US's public stream, next to the record from the `results` branch. Adds `Engine::snapshot` and `Engine::fills_from` (read-only) for it.
