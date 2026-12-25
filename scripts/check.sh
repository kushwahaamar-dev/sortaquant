#!/bin/sh
# Every check, in the order they are cheapest to fail. Run from anywhere.
set -eu
cd "$(dirname "$0")/.."

cargo fmt --all --check
cargo clippy --workspace --all-targets -- -D warnings
cargo clippy -p web --target wasm32-unknown-unknown -- -D warnings
cargo test -p engine
uv sync --quiet
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q

if command -v wasm-bindgen >/dev/null && command -v node >/dev/null; then
    scripts/check_wasm.sh
else
    echo "skipping the WebAssembly check: wasm-bindgen or node is not installed"
fi
