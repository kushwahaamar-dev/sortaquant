#!/bin/sh
# Runs the four commands for real and keeps their output in docs/examples, which README.md.tmpl quotes.
# It records 30 seconds and runs a live session for 10 minutes against the public streams, so it needs a network.
#
#   scripts/capture_examples.sh [SORTAQUANT]
set -eu
cd "$(dirname "$0")/.."
root=$PWD
sq=${1:-"$root/.venv/bin/sortaquant"}
hash=$(git rev-parse --short=12 HEAD)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"

show() {  # show FILE COMMAND...: print the command as typed, then what it printed
  file=$root/docs/examples/$1.txt
  shift
  { printf '$ %s\n' "$*"; sh -c "$*" 2>&1; } | sed "s#$sq#sortaquant#g; s#$hash#HASH#g" >"$file"
}

show record "$sq record --out tape --minutes 0.5 && find tape -name '*.gz' | sort"
show replay "$sq replay --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --code-hash $hash --out replay.json"
show live "$sq live --minutes 10 --code-hash $hash --out results/run.json"
mkdir -p results_branch/sessions/2026/12/25
cp results/run.json results_branch/sessions/2026/12/25/run.json
show study "$sq study --results results_branch"
