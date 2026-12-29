#!/bin/sh
# Rebuild the local browser asset. No crates or network access are required.
set -eu
cd "$(dirname "$0")/.."
export PATH="$HOME/.cargo/bin:$PATH"
cargo build --offline --locked --manifest-path rust/Cargo.toml --release --target wasm32-unknown-unknown
install -m 644 rust/target/wasm32-unknown-unknown/release/canvas_numerics.wasm web/canvas/numerics.wasm
