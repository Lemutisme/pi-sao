#!/usr/bin/env bash
# Regenerate every number, table, and figure of the report from the raw run files, then compile it.
#   ./reproduce.sh            # needs results/ (the results archive) and TeX Live with latexmk
#   ./reproduce.sh --no-pdf   # numbers only
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-.venv/bin/python}
[ -d results/procurement-gpt-6-luna ] || { echo "results/ is missing: unpack results-safeose27.tar.gz here" >&2; exit 1; }
"$PY" report/figures/make_data.py --results results --out report/figures >/dev/null
"$PY" report/figures/make_sao.py --procurement results/procurement-gpt-6-luna \
  --procurement2 results/procurement-qwen3.8-flash-next-iq3_xxs
"$PY" report/figures/make_worstq.py --results results/worst-case-q --out report/figures >/dev/null
[ "${1:-}" = --no-pdf ] && { echo "numbers in report/figures/"; exit 0; }
(cd report && latexmk -pdf -interaction=nonstopmode -quiet safeose.tex >/dev/null) \
  || { echo "safeose.tex failed; see report/safeose.log" >&2; exit 1; }
grep -E "^! |undefined" report/safeose.log | sort -u | head -5 || true
echo "compiled report/safeose.pdf"
