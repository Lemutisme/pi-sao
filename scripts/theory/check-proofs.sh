#!/usr/bin/env bash
# Compile the proof modules in dependency order and report their kernel assumptions.
set -euo pipefail
source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
proof_dir=$(mktemp -d)
trap 'rm -rf -- "$proof_dir"' EXIT
cp -- "$source_dir/ReleaseFacts.v" "$source_dir/ExpressionErrors.v" "$proof_dir/"
cd -- "$proof_dir"
coqc ReleaseFacts.v
coqc ExpressionErrors.v
coqchk -silent -o ReleaseFacts ExpressionErrors
