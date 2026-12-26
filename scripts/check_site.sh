#!/bin/sh
# The page's checks that need no browser: build the wasm, unit tests of the statistics, and the test that the
# page's engine writes the same fills as the native one. The browser checks are in site/tests/page_test.py.
set -eu
cd "$(dirname "$0")/.."
scripts/build_site.sh >/dev/null
tape="$(mktemp -d)/tape.json"
uv run python site/tests/make_tape.py "$tape"
node --test site/tests/stats.test.mjs site/tests/ui.test.mjs
SQ_TAPE="$tape" node --test site/tests/engine_equal.test.mjs
