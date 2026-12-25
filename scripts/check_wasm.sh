#!/bin/sh
# Builds the page's WebAssembly module and checks it gives the same bytes as Rust. Needs wasm-bindgen and node.
set -eu
cd "$(dirname "$0")/.."

cargo build -p web --target wasm32-unknown-unknown --release
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
wasm-bindgen --target nodejs --out-dir "$out" "${CARGO_TARGET_DIR:-target}/wasm32-unknown-unknown/release/web.wasm"
printf '{"type":"commonjs"}' > "$out/package.json"
node scripts/wasm_same.mjs "$out" engine/tests/golden/session-seed7.sha256
