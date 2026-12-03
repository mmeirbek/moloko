#!/usr/bin/env bash
# Builds and checks moloko desktop for Linux inside Docker (no Rust toolchain on the host):
# rustfmt, clippy, unit tests, then the AppImage and .deb in apps/desktop/build/bundle/.
#   CHECK_ONLY=1  — fmt, clippy and tests only (what CI runs)
set -euo pipefail

desktop="$(cd "$(dirname "$0")/.." && pwd)"
image="moloko-desktop-build:dev"
mkdir -p "$desktop/build/cargo" "$desktop/build/home"

docker build -q -t "$image" -f "$desktop/Dockerfile.build" "$desktop" >/dev/null

steps='cargo fmt --check && cargo clippy --all-targets --locked -- -D warnings && cargo test --locked'
if [ "${CHECK_ONLY:-0}" != "1" ]; then
  steps="$steps && cargo tauri build --bundles appimage,deb"
fi

docker run --rm \
  -u "$(id -u):$(id -g)" \
  -e HOME=/w/build/home \
  -e CARGO_HOME=/w/build/cargo \
  -e CARGO_TARGET_DIR=/w/build/target \
  -e APPIMAGE_EXTRACT_AND_RUN=1 \
  -v "$desktop":/w \
  -w /w/src-tauri \
  "$image" bash -c "$steps"

if [ "${CHECK_ONLY:-0}" != "1" ]; then
  rm -rf "$desktop/build/bundle"
  mkdir -p "$desktop/build/bundle"
  cp "$desktop"/build/target/release/bundle/appimage/*.AppImage "$desktop"/build/target/release/bundle/deb/*.deb "$desktop/build/bundle/"
  ls -lh "$desktop/build/bundle"
fi
