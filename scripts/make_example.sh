#!/bin/sh
# Turns the fixture (see make_fixture.py) into the example session file.
# Usage: scripts/make_example.sh FIXTURE_DIR
set -eu
cd "$(dirname "$0")/.."
fixture="${1:?fixture folder}"
uv run sortaquant replay --us "$fixture/us.jsonl.gz" --com "$fixture/com.jsonl.gz" \
  --config examples/session-1.config.json --code-hash "$(git rev-parse HEAD)" --out examples/session-1.example.json
