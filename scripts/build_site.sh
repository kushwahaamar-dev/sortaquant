#!/bin/sh
# Builds the web page's engine (WebAssembly) and copies the data it needs into site/.
# Needs the wasm32 target and wasm-bindgen-cli of the same version as Cargo.lock (cargo install wasm-bindgen-cli --version X).
# The result is site/, plain files, ready for GitHub Pages or Vercel.
set -eu
cd "$(dirname "$0")/.."
target="${CARGO_TARGET_DIR:-target}"
cargo build -p web --release --target wasm32-unknown-unknown -j 4
rm -rf site/pkg
wasm-bindgen --target web --no-typescript --out-dir site/pkg "$target/wasm32-unknown-unknown/release/web.wasm"
mkdir -p site/data
cp examples/session-1.example.json site/data/example.json
cp engine/data/instruments-*.json site/data/instruments.json
ls -l site/pkg
