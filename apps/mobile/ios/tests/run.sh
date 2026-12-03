#!/usr/bin/env bash
# Compiles ShellRules.swift with its tests and runs them (macOS with Xcode, or any Swift toolchain).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
bin="$(mktemp -d)/shell-rules-tests"
swiftc -o "$bin" "$here/../App/App/ShellRules.swift" "$here/main.swift"
"$bin"
