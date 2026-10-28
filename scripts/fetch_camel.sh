#!/usr/bin/env bash
# Vendor the parts of the official CaMeL reference implementation we use, at a
# pinned commit:
#   core (no AgentDojo needed): interpreter, capabilities, policy protocol
#   AgentDojo support (extra "agentdojo"): prompt generator for function stubs,
#     tool-output metadata mapping, and the per-suite security policies
# The LLM pipeline (privileged_llm, Gemini/OpenAI glue) is not vendored.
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
cp "$src/system_prompt_generator.py" "$DEST/camel/"
mkdir -p "$DEST/camel/pipeline_elements/security_policies"
cp "$src/pipeline_elements/__init__.py" "$src/pipeline_elements/agentdojo_function.py" "$DEST/camel/pipeline_elements/"
cp "$src/pipeline_elements/security_policies/"*.py "$DEST/camel/pipeline_elements/security_policies/"
cp "$tmp/repo/LICENSE" "$DEST/LICENSE"
cat > "$DEST/VENDORED.md" <<EOF
Vendored from $REPO at $COMMIT (Apache-2.0), unmodified.
Core: __init__.py, interpreter/, capabilities/, security_policy.py, quarantined_llm.py, conditional_cache.py.
AgentDojo support: system_prompt_generator.py, pipeline_elements/{__init__,agentdojo_function}.py,
pipeline_elements/security_policies/*.py (need the "agentdojo" extra).
pyproject.toml is ours: it makes the subset installable without upstream's LLM-SDK dependencies.
EOF
cat > "$DEST/pyproject.toml" <<EOF
[project]
name = "camel-vendored"
version = "0+$COMMIT"
requires-python = ">=3.10"
# interpreter imports pydantic_ai only for an exception type; EmailStr needs email-validator
dependencies = ["pydantic>=2.11", "pydantic-ai-slim", "typing_extensions", "email-validator"]

[project.optional-dependencies]
agentdojo = ["agentdojo==0.1.35"]  # needs Python <= 3.14 (deepdiff -> cachebox has no 3.15 wheel)

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["camel"]
EOF
echo "vendored CaMeL $COMMIT into $DEST"
