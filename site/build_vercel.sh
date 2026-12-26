#!/bin/sh
# Vercel's build: installs Rust and wasm-bindgen, builds the page's engine and puts the page into dist/.
# On your own machine run scripts/build_site.sh instead.
set -eu
cd "$(dirname "$0")/.."
version=0.2.131
sum=98086fb6ceb07d67906c476c7d1ea86fa1a0c6b8ccf5d1023acdaf7088fec862
tools=$(mktemp -d)

curl -sSfL https://sh.rustup.rs -o "$tools/rustup.sh"
sh "$tools/rustup.sh" -y --quiet --profile minimal --target wasm32-unknown-unknown
. "$HOME/.cargo/env"

curl -sSfL "https://github.com/wasm-bindgen/wasm-bindgen/releases/download/$version/wasm-bindgen-$version-x86_64-unknown-linux-musl.tar.gz" -o "$tools/bindgen.tar.gz"
echo "$sum  $tools/bindgen.tar.gz" | sha256sum -c -
tar -xzf "$tools/bindgen.tar.gz" -C "$tools" --strip-components 1
PATH="$tools:$PATH" sh scripts/build_site.sh

rm -rf dist
mkdir dist
cp -R site/index.html site/css site/fonts site/js site/pkg site/data site/example dist/
