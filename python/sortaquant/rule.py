"""The rule of the study, in one place. docs/STUDY.md states the same values and a test compares the two."""

import datetime as dt

STUDY_TAG = "study-1"
FEE_CHANGE_US = 1_800_014_400_000_000
"""2027-01-15 12:00 UTC, which is 7:00 in New York: Binance.US charges its new fees from then."""
SESSION_MINUTES = 50
SESSION_HOURS_UTC = (3, 9, 15, 21)
"""Hours at which a session is scheduled; the workflow starts it a few minutes past the hour."""

LATEST_TAG_DAY = "2027-01-03"
"""The tag has to exist before the first session of this UTC day. Later than this and the days that fit before
the fee change leave too little margin over MIN_DAYS once a few sessions are dropped."""

HEADLINE = "plain-strict-free"
GENEROUS = "plain-touch-free"
BIG_TWO = ("BTC", "ETH")
"""Pairs whose symbol starts with these make most of the fills. The summary also shows the pooled result
without them."""
JANUARY = "plain-strict-jan"
JANUARY_GENEROUS = "plain-touch-jan"
LEVEL = 0.95
METHOD = "t_allow"
"""Student's t on days, from the ratio's per-day pulls, widened for day-to-day dependence. See
docs/STUDY.md."""
ALPHA = 0.05
"""Family error rate for the pair-by-pair table, held with Holm's procedure over the pairs that traded."""
MIN_DAYS = 10
"""Fewer days than this and the answer is "can't tell" whatever the interval says."""
MIN_PAIR_DAYS = 8
"""A pair is tested only if its maker orders were filled on at least this many days. Fewer, and it is
reported as too thin to test and left out of the correction for looking at many pairs."""

MIN_SESSION_US = 45 * 60 * 1_000_000
MAX_STALE_SHARE = 0.10
MAX_UNREADABLE_SHARE = 0.01
"""A session counts only if it lasted at least 45 minutes and the live replay matched. It must also have
the depth feed lost for at most MAX_STALE_SHARE of pair-time, at most MAX_UNREADABLE_SHARE of its frames
unreadable, and at least one fill of the plain maker."""

COMPARISONS = (
    ("leader-strict-free", "plain-strict-free"),
    ("brain-strict-free", "plain-strict-free"),
    ("brain-strict-free", "calm-strict-free"),
    ("brain-strict-free", "coin-strict-free"),
)
"""Each pair is (A, B): how much better A did than B, on the same days."""

WORDING = {
    "yes": (
        "Yes. Over {days} days the plain maker earned {bp:+.2f} basis points of the money it traded "
        "(95% interval {lo:+.2f} to {hi:+.2f}), after fees and after selling off what it held. {scope}"
    ),
    "no": (
        "No. Over {days} days the plain maker lost {loss:.2f} basis points of the money it traded "
        "(95% interval {lo:+.2f} to {hi:+.2f}), after fees and after selling off what it held, "
        "and the whole interval is below zero. {scope}"
    ),
    "cant_tell": (
        "Can't tell. Over {days} days the plain maker made {bp:+.2f} basis points of the money it traded "
        "(95% interval {lo:+.2f} to {hi:+.2f}), and that interval {why}. {more}{scope}"
    ),
}
_TIMES = ", ".join(f"{h:02d}:07" for h in SESSION_HOURS_UTC[:-1]) + f" and {SESSION_HOURS_UTC[-1]:02d}:07"
_SHARE = round(100 * len(SESSION_HOURS_UTC) * SESSION_MINUTES / (24 * 60))
SCOPE = (
    "This is paper money on Binance.US from {first} to {last}, in "
    f"{len(SESSION_HOURS_UTC)} sessions of {SESSION_MINUTES} minutes a day (at {_TIMES} UTC, about {_SHARE}% "
    "of the day), with the strict queue rule, orders of 50 dollars, and making free of fees. It is a slow "
    "maker: its orders reach the exchange 100 milliseconds after it decides, and the prices it reads are "
    "already late when they arrive (about 85 milliseconds on the tape recorded on one Mac, about 70 and 55 "
    "on two GitHub runners in a rehearsal), so it says nothing about a fast maker."
)


def sessions_from(day: str) -> list[int]:
    """Start times (microseconds) of the scheduled sessions that can finish before the fee change, from the
    first one on UTC day `day` (YYYY-MM-DD). A session is not started if it could not end five minutes before
    the change, which is what scripts/forward.sh checks."""
    first = dt.datetime.fromisoformat(day).replace(tzinfo=dt.UTC)
    latest_start = FEE_CHANGE_US - (SESSION_MINUTES + 5) * 60 * 1_000_000
    starts = []
    for offset in range(60):
        for hour in SESSION_HOURS_UTC:
            at = int((first + dt.timedelta(days=offset, hours=hour, minutes=7)).timestamp() * 1_000_000)
            if at <= latest_start:
                starts.append(at)
    return starts
