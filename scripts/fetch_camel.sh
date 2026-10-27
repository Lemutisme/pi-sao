#!/usr/bin/env bash
# Vendor the framework-independent part of the official CaMeL reference
# implementation (interpreter + capabilities + policy protocol) at a pinned
# commit. The rest of the repo (AgentDojo pipelines, prompt generator) pulls in
# agentdojo/openai/vertex and is not needed.
set -euo pipefail

REPO=https://github.com/google-research/camel-prompt-injection
COMMIT=f083b6b396399d3b3c7f2ddaf613a5945eaf32d8   # inspected 2026-10-27
ROOT=$(cd "$(dirname "$0")/.." && pwd)
DEST=$ROOT/third_party/camel

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git clone --quiet "$REPO" "$tmp/repo"
git -C "$tmp/repo" checkout --quiet "$COMMIT"

rm -rf "$DEST"
mkdir -p "$DEST/camel"
src=$tmp/repo/src/camel
cp -r "$src/interpreter" "$src/capabilities" "$DEST/camel/"
cp "$src/__init__.py" "$src/security_policy.py" "$src/quarantined_llm.py" "$src/conditional_cache.py" "$DEST/camel/"
cp "$tmp/repo/LICENSE" "$DEST/LICENSE"
cat > "$DEST/VENDORED.md" <<EOF
Vendored from $REPO at $COMMIT (Apache-2.0), unmodified.
Files: __init__.py, interpreter/, capabilities/, security_policy.py, quarantined_llm.py, conditional_cache.py.
pyproject.toml is ours: it makes the subset installable without upstream's agentdojo/LLM-SDK dependencies.
EOF
cat > "$DEST/pyproject.toml" <<EOF
[project]
name = "camel-vendored"
version = "0+$COMMIT"
requires-python = ">=3.10"
# interpreter imports pydantic_ai only for an exception type; EmailStr needs email-validator
dependencies = ["pydantic>=2.11", "pydantic-ai-slim", "typing_extensions", "email-validator"]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["camel"]
EOF
echo "vendored CaMeL $COMMIT into $DEST"
