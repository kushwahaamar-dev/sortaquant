# Changelog

## 0.2.0 (in progress, branch `study`)

- The Rust engine replaces the Python engine. The contract (events, instruments, configuration, strategy trait, session format, results layout) is in place; only the `plain` strategy with the strict queue rule runs.
- The slow brain (a language-model risk layer) was never connected to anything and is removed.
- The static "Gate 1" table, the hand-typed edge claims, the Sharpe ratios and the `audit` command are removed.
