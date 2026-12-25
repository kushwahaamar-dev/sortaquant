# Changelog

## 0.2.0 (in progress, branch `study`)

- The Rust engine replaces the Python engine. The contract (events, instruments, configuration, strategy trait, session format, results layout) is in place; only the `plain` strategy with the strict queue rule runs.
- The slow brain (a language-model risk layer) was never connected to anything and is removed.
- The static "Gate 1" table, the hand-typed edge claims, the Sharpe ratios and the `audit` command are removed.
- The queue rules `touch` and `pro_rata` run next to `strict`, and the strategies `calm` and `coin` next to `plain`. A new order that would trade on arrival is turned away (orders are post-only). A lost feed cancels every order and forgets the book.
- The engine's clock now comes from the times on the events, so a replay, a live session and a tape cut into pieces give the same bytes. Stale feeds and finished unwinds ask the strategy again at once.
- A book message that arrives just before the trade it shows no longer counts that trade twice in the queue.
