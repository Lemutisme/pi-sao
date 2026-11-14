#!/usr/bin/env bash
# Regenerate every number, table, and figure input of the paper from the raw result files, then compile both
# builds: sigconf.tex (ACM, course report) and usenix.tex (USENIX Security '27 submission, 13-page body).
#   scripts/make-paper-numbers.sh [--no-pdf]
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=$HOME/.local/bin:$PATH
.venv/bin/python paper/figures/make_data.py >/dev/null
P=results/ni/presence
PYTHONPATH=gateway/src:bench/src .venv/bin/python paper/figures/make_ni.py \
  --oracle $P/ni-final-robust.jsonl $P/ni-final.jsonl --equality $P/exact-equality.json \
  --disclosure $P/disclosure.jsonl --dojo $P/dojo.jsonl --refusals $P/dojo-refusals-audit.json \
  --trust $P/trust-model/summary.json --exposure results/ni/task_exposure.json \
  --robust-run results/agentdojo-full-v3-robust --first-run results/agentdojo-full-v3-hybrid \
  --final-run results/agentdojo-full-v3-membership --qcache results/ni/qcache --v2 results/agentdojo-full-v2 \
  --implementation >/dev/null
[ "${1:-}" = --no-pdf ] || (cd paper && for main in sigconf usenix; do
  latexmk -pdf -interaction=nonstopmode -quiet $main.tex >/dev/null || { echo "$main.tex failed" >&2; exit 1; }
done)
