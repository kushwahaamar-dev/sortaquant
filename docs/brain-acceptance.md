# The brain: what has to hold, written before it was tested

Written on 2026-12-25 at about 11:00 UTC, before any of the brain's code existed. The commit time of this file is the
evidence. Nothing here was changed after the first evaluation; later notes go in docs/brain-results.md.

## What I had seen before writing this

The exploratory notes in docs/what-the-tape-says.md used the first 30 minutes of tape (10:22 to 10:52 UTC). I also
looked at how often one-second and shorter mid-price returns are exactly zero. That is why the clock below is one
second and why the volatility floor exists.

## Fitting hours and hold-out

- Fitting hours: receive time from 2026-12-25 10:30:00 UTC up to but not including 11:30:00 UTC. This is a Christmas
  morning in Asia and Europe, so it is a thin market. The brain is fitted on nothing else.
- Hold-out: everything recorded from 11:30:00 UTC on. The replay starts at 11:29:00 so signals are warm at 11:30:00.
- The fit writes engine/data/brain-params.json with the sha256 of every input line it used, the window, the number of
  lines, and the engine commit.

## The design that is fixed in advance

- One decision clock: receive time cut into whole seconds. Every signal updates once per second from the last mid
  price, spread and trades seen in that second. If a second has no message the last values carry forward, up to 120 s;
  after that the signals restart and report that they are warming up.
- Return: the change of the log mid over the second, in basis points, divided by a volatility estimate made from
  earlier seconds only (halflife 60 s). The estimate cannot fall below a quarter of the pair's median spread.
- Change points: Adams and MacKay run-length recursion, normal-inverse-gamma prior (mean 0, kappa 0.1, alpha 2, beta 2)
  on the standardised returns, hazard 1/120 per second, run lengths cut at 120. Alarm statistic: the posterior mass on
  run lengths 0 to 4. An alarm starts when it reaches 0.5.
- Toxicity: signed trade value over the last minute (exponential weights, halflife 30 s) divided by the square root of
  the sum of squared trade values with the same weights. That is the one-sided flow in standard deviations of what
  balanced random flow would show. Its size and sign are both kept.
- Hidden Markov model: three states, diagonal normal emissions on three numbers per second (log of ten-second realised
  volatility over the pair's median, log spread over the pair's median, log of one plus the absolute toxicity).
  Transition matrix, start probabilities, means and variances all learnt by Baum-Welch, one fit pooled over all pairs,
  initialised from the quantiles of volatility. After fitting the states are sorted by the volatility mean. State 0
  is called calm, 1 active, 2 stressed.
- Gate (used only for signals that pass the information test below): out when P(stressed) is at least 0.5, or an alarm
  started in the last 10 s, or toxicity is at least 3 in size, for the signals that pass.

## Acceptance numbers

Change points (checked on synthetic tests and the hold-out tape):
- C1. Calm: on 20 independent hours of 1-second Student-t returns (4 degrees of freedom, unit variance), at most
  1.0 alarm starts per hour on average.
- C2. Jump: with a +8 or -8 standard deviation step added to the same calm series at random times after the first
  ten minutes, an alarm starts within 3 seconds in at least 90 % of 400 trials. Steps of 4 and 6 are reported with no
  threshold.
- C3. On the hold-out tape, for the 8 busiest pairs, the median number of alarm starts per pair-hour is at most 8.
  Real jumps (a one-second return of 6 standardised units or more) are counted and the share followed by an alarm
  within 3 seconds is reported with no threshold.

Hidden Markov model (hold-out):
- H1. Every diagonal of the learnt transition matrix is at least 0.9, and adjacent state means of the volatility
  number differ by at least 0.5 (it is a log).
- H2. Time in the stressed state is between 0.5 % and 15 % of the hold-out, and time in the calm state at least 50 %.

Does a signal carry anything (hold-out, 8 busiest pairs pooled):
- I1. Target: the next 30 seconds' absolute change of the mid is in the top fifth, where "top fifth" is the pair's own
  80th percentile in the fitting hours. A signal carries something if its area under the ROC curve for that target is
  at least 0.55 and exceeds the area of the trailing ten-second realised volatility (the one-line rule) by at least
  0.01. Signals tested: P(stressed), the change-point mass, toxicity in size.
- I2. Toxicity's sign: the correlation between signed toxicity and the next 30 seconds' signed mid change is at least
  0.05, otherwise the sign is not used.
- A signal that fails is reported as carrying nothing and is not in the gate.

Quoting (hold-out, replay with the strict queue rule):
- Q1. The brain quotes at least 70 % of the time that plain does.
- Everything else about money (fills, markouts, net) is reported, not an acceptance number.

## Counting

Every configuration I run on either the fitting hours or the hold-out is counted in docs/brain-results.md, with the
number of times the hold-out was looked at. The settings above are the first and only configuration unless that file
says otherwise.
