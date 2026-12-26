#!/bin/sh
# One scheduled session from start to finish. The workflow calls it with the code of the tag already built.
#
#   REMOTE=<git url> CODE_HASH=<commit of the tag> scripts/forward.sh
#
# Before the study window closes it runs the live session and publishes the run file, even when the session's own check
# failed (the file says so, and the study leaves such sessions out). After the window it publishes the verdict once.
set -eu
cd "$(dirname "$0")/.."
: "${REMOTE:?}" "${CODE_HASH:?}"
SORTAQUANT=${SORTAQUANT:-"$PWD/.venv/bin/sortaquant"}
export SORTAQUANT
minutes=${SESSION_MINUTES:-50}
window_end=1800014400   # 2027-01-15 12:00 UTC, 7:00 in New York, when Binance.US changes its fees
now=${FORWARD_NOW:-$(date -u +%s)}

if [ "$now" -ge $((window_end - (minutes + 5) * 60)) ]; then
  echo "The study window is closed; a session now would not finish before the fees change."
  exec scripts/publish_result.sh final
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
status=0
env -u REMOTE -u GITHUB_TOKEN "$SORTAQUANT" live --minutes "$minutes" --code-hash "$CODE_HASH" --out "$work/run.json" || status=$?
if [ -f "$work/run.json" ]; then
  scripts/publish_result.sh add "$work/run.json"
fi
exit "$status"
