#!/usr/bin/env bash
# The worst-case-Q experiment over every suite, offline (no model): replays the recorded programs of NLIP-Guard v2's
# Nemotron run (AgentDojo) and of the gpt-6-luna procurement run under B3 and B4 with an adversarial Q. One process
# per suite (each holds its own gateway). Writes results/worst-case-q/<suite>-<config>.jsonl.
#   experiments/run-worst-case-q.sh
set -euo pipefail
cd "$(dirname "$0")"
while [ ! -d gateway/src ]; do cd ..; done   # the repository root (also from pi-sao/hackathon/experiments)
PY=${PYTHON:-.venv/bin/python}
EXP=$( [ -f experiments/worst_case_q.py ] && echo experiments/worst_case_q.py || echo hackathon/experiments/worst_case_q.py )
OUT=results/worst-case-q
export PYTHONPATH=gateway/src:bench/src${PYTHONPATH:+:$PYTHONPATH}
mkdir -p "$OUT"
pids=()
for s in banking slack travel workspace; do
  "$PY" "$EXP" --suite "agentdojo/$s" --recorded "results/agentdojo-full-v2/nlip-guard/**/b4-$s*.jsonl" \
    --out "$OUT" >"$OUT/$s.log" 2>&1 &
  pids+=($!)
done
"$PY" "$EXP" --suite procurement --recorded "results/procurement-gpt-6-luna/b4-rep*.jsonl" --out "$OUT" \
  >"$OUT/procurement.log" 2>&1 &
pids+=($!)
status=0
for p in "${pids[@]}"; do wait "$p" || status=1; done
grep -h "episodes ->" "$OUT"/*.log
exit $status
