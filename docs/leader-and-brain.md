# The leader and the brain

Two strategies on top of `plain`. Neither can see its own queue position, and both go through the same engine, so a
session replayed from its raw lines gives the same fills.

## leader

Fair value is the leader's mid (the same asset on Binance.com, quoted in USDT) times one plus a learnt offset. The
offset is the pair's own mid over the leader's mid, averaged with a time constant of 60 seconds. It is about 4 basis
points for dollar pairs and near zero for USDT pairs, because USDT trades slightly under a dollar (see
docs/what-the-tape-says.md).

Plain would join the best bid and best ask. The leader strategy leaves that quote alone unless the leader has moved
past it. A bid is passed when fair value is below it by more than the edge, and then it moves down to the highest
price at or below `fair * (1 + edge)`. An ask is passed when fair value is above it by more than the edge, and moves
up to the lowest price at or above `fair * (1 - edge)`. A quote the leader has not passed stays at the touch. A quote
that moves loses its place in the queue, which is the cost. When there is no leader
price, or it is more than a second old, it quotes like plain. The reason shown to people is
`LeaderMovedPast` while it is holding a moved quote.

The edge is `leader_edge_bp` in the configuration. It is left out of the session file when it has its default of
0 bp, which means "moved as soon as fair value passes the quote". An earlier version quoted at least `edge` away from
fair value at all times, with a default of 2 bp picked from four values on the fitting hours (docs/brain-sweep.md); that
made it a quoter 2 bp wide with far fewer fills, not a strategy that pulls a passed quote, and it is gone. The new
default was fixed before the rerun, and the tolerances 0.5, 1 and 2 bp are only a sensitivity check in
docs/EXPLORATORY.md.

## brain

Plain, with the quotes taken away while the regime signals say the market is dangerous. All signals run on one clock:
receive time cut into whole seconds, read from the last book and the trades of that second (`brain/sampler.rs`). They
are:

- the one-second return divided by a volatility estimate from earlier seconds, fed to a change-point detector
  (`brain/bocpd.rs`), which reports the probability that the last change was at most four seconds ago;
- a three-state hidden Markov model on log volatility, log spread and log of one plus the size of one-sided trade
  flow (`brain/hmm.rs`), with every parameter learnt;
- one-sided trade flow, in standard deviations of what balanced random flow would show.

Which of them close the gate is decided by the information test in docs/brain-acceptance.md and written to the
`gate` entry of engine/data/brain-params.json by `scripts/brain_study.py report`. A signal that fails the test is
computed and traced but does not close the gate. The results are in docs/brain-results.md.

Parameters come from `scripts/brain_study.py fit`: lines received from 10:30:00 to 11:30:00 UTC on 25 December 2026,
the file records their sha256, the number of lines and the engine commit. Pairs whose median ten-second volatility in
those hours is under 0.05 bp (the stablecoin pairs) are left out of the fit and take the median scale of the others.

## What changed outside these files

- `Strategy` has a second method, `on_trade`, called before `decide` for each trade of the pair. It does nothing by
  default. The engine calls it in one place.
- `Config` has one new field, `leader_edge_bp`. The schema in schema/ was regenerated. No other schema entry moved.
- `exp` and `ln` are written out in `math.rs` from additions and multiplications, so a native build and a WebAssembly
  build give the same bits. The brain uses nothing else from the platform's maths library. The WebAssembly build has
  not been run, so that claim is only tested against the platform's own functions on the native side.

## Running it

    uv run maturin develop --release
    python3 scripts/tape_notes.py TAPE_DIR
    python3 scripts/brain_study.py fit TAPE_DIR
    python3 scripts/brain_study.py sweep TAPE_DIR --workdir DIR
    python3 scripts/brain_study.py report TAPE_DIR --until 2026-12-25T12:30:00 --workdir DIR

## Tests that were broken once on purpose

Each change below was made by hand, the named test run, and the change undone. One was not caught the first time.

| change | caught by |
| --- | --- |
| leader: sign of the bid rule flipped | `a_leader_that_has_not_moved_leaves_both_quotes_where_plain_puts_them`, `the_edge_is_how_far_the_leader_may_go_past_a_quote_before_it_moves` |
| leader: sign of the ask rule flipped | `a_leader_that_has_not_moved_leaves_both_quotes_where_plain_puts_them` |
| sampler: a second closes with the book of the event after it | `a_second_closes_with_the_book_from_before_the_edge` |
| sampler: sign of trade flow flipped | `flow_is_zero_for_balanced_trades_and_large_for_one_sided_ones` |
| gate: alarm hold inverted | `it_warms_up_then_quotes_then_stays_out_after_a_jump` |
| change points: run-length mass not normalised | `the_mass_on_run_lengths_always_adds_up_to_one`, `a_big_step_is_noticed_at_once` |
| `exp`: series cut from 16 terms to 4 | `exp_and_ln_match_the_platform_versions` |
| hidden Markov model: states not sorted | not caught at first; `sorting_moves_every_part_of_a_state_together` was added and then caught it |
