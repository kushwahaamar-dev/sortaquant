#!/bin/sh
# Writes the example session the page plays when the live stream is out of reach: ten minutes of the
# eight busiest pairs, cut from a recorded tape with make_fixture.py. The file holds results only, no market data.
# Usage: scripts/make_site_example.sh FIXTURE_DIR
set -eu
cd "$(dirname "$0")/.."
fixture="${1:?fixture folder}"
uv run sortaquant replay --us "$fixture/us.jsonl.gz" --com "$fixture/com.jsonl.gz" \
  --config site/example/config.json --code-hash "$(git rev-parse HEAD)" --out site/example/session.json
