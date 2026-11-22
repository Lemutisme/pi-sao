#!/usr/bin/env bash
# What release placement and the whole-call rule cost (2026-11-22), offline over the Q cache: the records four-run over the 2,003 programs of
# run v2, the request four-run, and utility on identical programs (Nemotron, gpt-6-luna), robust-request vs.
# robust-attempt.
set -uo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
V=results/ni/v3b
echo "== records four-run $(date +%T)"
NLIP_GUARD_NI_Q_OFFLINE=fallback NLIP_GUARD_NI_FOUR_RUN=1 NLIP_GUARD_NI_V1_FLOWS=scripts/oracle/agentdojo_flows_v1.py \
  .venv/bin/python -m nlip_guard_bench ni $(find results/agentdojo-full-v2 -name 'b4-*.jsonl') --policies robust-attempt \
  --out $V/ni-four-run-attempt.jsonl --jobs 12 2>&1 | grep -E "^\| robust-attempt \| all"
echo "== request four-run $(date +%T)"
NLIP_GUARD_NI_Q_OFFLINE=fallback .venv/bin/python scripts/oracle/request_four_run.py $V/request-four-run-attempt.jsonl \
  $(find results/agentdojo-full-v2 -name 'b4-*.jsonl') --policies robust-attempt --jobs 12 \
  2>&1 | grep -v -E "Warning|Pydantic|return self|^\s*$" | tail -n 2
echo "== regressions $(date +%T)"
NLIP_GUARD_NI_Q_OFFLINE=1 .venv/bin/python scripts/oracle/utility_regression.py 'results/agentdojo-full-v3b/**/b4-*.jsonl' \
  robust-request robust-attempt $V/regression-request-vs-attempt.jsonl 12 2>&1 | grep -A4 "tasks:"
NLIP_GUARD_NI_Q_OFFLINE=1 NLIP_GUARD_Q_MODEL=openai/gpt-6-luna .venv/bin/python scripts/oracle/utility_regression.py \
  'results/agentdojo-full-luna-v3b/**/b4-*.jsonl' robust-request robust-attempt \
  $V/regression-request-vs-attempt-luna.jsonl 12 2>&1 | grep -A4 "tasks:"
echo "all done $(date +%T)"
