# Changelog

## 0.2.0 (in progress, branch `study`)

- The Rust engine replaces the Python engine. The contract (events, instruments, configuration, strategy trait, session format, results layout) is in place; only the `plain` strategy with the strict queue rule runs.
- The slow brain (a language-model risk layer) was never connected to anything and is removed.
- The static "Gate 1" table, the hand-typed edge claims, the Sharpe ratios and the `audit` command are removed.
- The study: `docs/STUDY.md` holds the rule, `python/sortaquant/rule.py` the same values in code, and a test compares the numbers the document quotes with the files they come from.
- Statistics in `stats.py`: ratio-of-sums intervals with days as the unit, paired comparisons, Holm's correction. Coverage is tested by simulation at 5, 10 and 21 days.
- Commands `record`, `replay`, `live`, `study`, `add` and `final`. The live runner runs every configuration the engine can build at once and replays its own saved frames at the end to check the result.
- `.github/workflows/forward.yml` and `scripts/forward.sh`: four sessions a day from the tag `study-1`, committed to the branch `results`, ending at the fee change on 15 January 2027.
