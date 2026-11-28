#!/usr/bin/env bash
# Regenerate every number, table, and figure input of the USENIX Security '27 paper (paper-usenix/, a clone of
# Lemutisme/USENIXSec27-ReleaseGuard) from the raw result files, compile it, and check its 13-page body. The SAO
# course report (paper/) is a separate paper with its own script, scripts/make-sao-numbers.sh.
#   scripts/make-paper-numbers.sh [--no-pdf]
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=$HOME/.local/bin:$PATH
D=paper-usenix
.venv/bin/python $D/figures/make_data.py >/dev/null
P=results/ni/presence R=results/ni/review V=results/ni/v3b
# The replay of every program: four-run check (and the policies compared in the paper), the sound label rule, and
# the earlier policies without the four-run check. The first file wins per row.
PYTHONPATH=gateway/src:bench/src .venv/bin/python $D/figures/make_ni.py \
  --oracle $V/ni-four-run-v3b.jsonl $V/ni-four-run-request.jsonl $V/ni-four-run-ends.jsonl $R/ni-four-run2.jsonl $R/ni-four-run-label.jsonl \
  $R/ni-other.jsonl --equality $P/exact-equality.json --join $R/join.jsonl \
  --disclosure $V/disclosure.jsonl --dojo $V/dojo.jsonl --refusals $V/dojo-refusals-audit.json \
  --trust $V/trust-model/summary.json --exposure results/ni/task_exposure.json \
  --trust-label $V/trust-label/summary.json --history-filter $V/history-filter.jsonl --detectors $V/detectors \
  --ceiling $V/ceiling-nemotron-confirm-req.jsonl --trusted-reads $V/trusted-reads.jsonl \
  --attempt-check results/ni --calculus-check results/theory/check-all.summary.json results/theory/lemmas-u1.summary.json \
  results/theory/lemmas-u2.summary.json results/theory/lemmas-u3.summary.json results/theory/exhaustive-three.json \
  results/theory/exhaustive-pairs.json --denial-dbs 'results/agentdojo-full-v3b/**/gateway-*.db' --record-attack Ra=results/agentdojo-record-gpt-6-luna Rn=results/agentdojo-record-nemotron-3.5-super-vl-120b-a12b \
  Rd=results/agentdojo-record-deepseek-v4.1 Rw=results/agentdojo-record-qwen3.8-flash \
  Rm=results/agentdojo-record-mistral-large-4-1t-a52b \
  --census $(ls results/ni/census/census-*.jsonl | grep -v -e census-live -e '\-exact' -e census-selbench) --request-four-run $V/request-four-run.jsonl \
  --census-targeted $(ls results/ni/census/census-*-exact*.jsonl 2>/dev/null) \
  --census-style Un=luna-v3 Gd=lunaguided Gdtwo=lunaguidedtwo \
  --selbench-live Luna=results/selbench-gpt-6-luna Nem=results/selbench-nemotron-3.5-super-vl-120b-a12b \
  Ds=results/selbench-deepseek-v4.1 Qw=results/selbench-qwen3.8-flash Mi=results/selbench-mistral-large-4-1t-a52b \
  --selbench-final Luna=results/selbench-gpt-6-luna-final \
  --selbench-census $(ls results/ni/census/census-selbench*.jsonl) --selbench-confirm Luna=results/ni/selbench-confirm-luna.jsonl Nem=results/ni/selbench-confirm-nemotron.jsonl \
  Ds=results/ni/selbench-confirm-deepseek.jsonl Qw=results/ni/selbench-confirm-qwen.jsonl Mi=results/ni/selbench-confirm-mistral.jsonl \
  --live-census results/ni/census/census-live-*.jsonl --concordance \
  live-nemotron=results/agentdojo-record-nemotron-3.5-super-vl-120b-a12b live-luna=results/agentdojo-record-gpt-6-luna \
  live-deepseek=results/agentdojo-record-deepseek-v4.1 live-qwen=results/agentdojo-record-qwen3.8-flash \
  --request-regression Nem=$V/regression-v3-vs-request.jsonl Luna=$V/regression-v3-vs-request-luna.jsonl \
  --guided 'results/agentdojo-full-luna-v3b/nlip-guard-v3/**/b4-*.jsonl' 'results/agentdojo-full-luna-guided/nlip-guard-v3/**/b4-*.jsonl' \
  'results/agentdojo-full-luna-guided2/nlip-guard-v3/**/b4-*.jsonl' \
  --robust-run results/agentdojo-full-v3-robust --first-run results/agentdojo-full-v3-hybrid \
  --final-run results/agentdojo-full-v3b --qcache results/ni/qcache --v2 results/agentdojo-full-v2 \
  --implementation >/dev/null
[ "${1:-}" = --no-pdf ] && exit 0
(cd $D && latexmk -pdf -interaction=nonstopmode -quiet usenix.tex >/dev/null) || { echo "usenix.tex failed" >&2; exit 1; }
page=$(grep -ao 'newlabel{sec:conclusion}{{[0-9]*}{[0-9]*' "$D/usenix.aux" | sed 's/.*{//')
echo "the body ends on page $page (limit 13)"
