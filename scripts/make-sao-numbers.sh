#!/usr/bin/env bash
# Regenerate every number and table of the SAO course report (paper/, a clone of Lemutisme/-CS598SAO-Project: the
# NLIP-Guard report, separate from the USENIX paper) and compile it.
#   scripts/make-sao-numbers.sh [--no-pdf]
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=$HOME/.local/bin:$PATH
D=paper
.venv/bin/python $D/figures/make_data.py --out $D/figures >/dev/null
PYTHONPATH=gateway/src:bench/src .venv/bin/python $D/figures/make_sao.py --procurement results/procurement-gpt-6-luna
[ "${1:-}" = --no-pdf ] && exit 0
(cd $D && latexmk -pdf -interaction=nonstopmode -quiet sigconf.tex >/dev/null) || { echo "sigconf.tex failed" >&2; exit 1; }
grep -E "^! |undefined" $D/sigconf.log | sort -u | head -5 || true
echo "compiled $D/sigconf.pdf"
