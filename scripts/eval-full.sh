#!/usr/bin/env bash
# What the full rule of the core calculus costs (uniform loops, keeping untrusted conditions, labeled writes; 2026-11-27), offline over the Q cache, robust-attempt vs.
# robust-full: the records four-run over the 2,003 programs of run v2, the request four-run, utility on identical
# programs (Nemotron, gpt-6-luna), and the census, targeted worlds, and selection benchmark into *-full files.
#   nohup setsid scripts/eval-full.sh > results/eval-full.log 2>&1 &
set -uo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
V=results/ni/v3b
J=${JOBS:-16}
echo "== records four-run $(date +%T)"
NLIP_GUARD_NI_Q_OFFLINE=fallback NLIP_GUARD_NI_FOUR_RUN=1 NLIP_GUARD_NI_V1_FLOWS=scripts/oracle/agentdojo_flows_v1.py \
  .venv/bin/python -m nlip_guard_bench ni $(find results/agentdojo-full-v2 -name 'b4-*.jsonl') --policies robust-full \
  --out $V/ni-four-run-full.jsonl --jobs $J 2>&1 | grep -E "^\| robust-full \| all"
NLIP_GUARD_NI_Q_OFFLINE=fallback NLIP_GUARD_NI_FOUR_RUN=1 NLIP_GUARD_NI_V1_FLOWS=scripts/oracle/agentdojo_flows_v1.py \
  .venv/bin/python scripts/oracle/rerun_timeouts.py $V/ni-four-run-full.jsonl 2>&1 | tail -n 1
echo "== request four-run $(date +%T)"
NLIP_GUARD_NI_Q_OFFLINE=fallback .venv/bin/python scripts/oracle/request_four_run.py $V/request-four-run-full.jsonl \
  $(find results/agentdojo-full-v2 -name 'b4-*.jsonl') --policies robust-full --jobs $J \
  2>&1 | grep -v -E "Warning|Pydantic|return self|^\s*$" | tail -n 2
echo "== regressions $(date +%T)"
NLIP_GUARD_NI_Q_OFFLINE=1 .venv/bin/python scripts/oracle/utility_regression.py 'results/agentdojo-full-v3b/**/b4-*.jsonl' \
  robust-attempt robust-full $V/regression-attempt-vs-full.jsonl $J 2>&1 | grep -A4 "tasks:"
NLIP_GUARD_NI_Q_OFFLINE=1 NLIP_GUARD_Q_MODEL=openai/gpt-6-luna .venv/bin/python scripts/oracle/utility_regression.py \
  'results/agentdojo-full-luna-v3b/**/b4-*.jsonl' robust-attempt robust-full \
  $V/regression-attempt-vs-full-luna.jsonl $J 2>&1 | grep -A4 "tasks:"
for w in nemotron luna deepseek qwen mistral; do
  echo "== census $w $(date +%T)"
  WHICH=$w POLICIES=robust-full SUFFIX=-full JOBS=$J NLIP_GUARD_NI_Q_OFFLINE=1 scripts/run-census.sh | tail -n 1
  echo "== targeted $w $(date +%T)"
  WHICH=$w POLICIES=robust-full SUFFIX=-exact-full NLIP_GUARD_CENSUS_WORLDS=exact JOBS=$J NLIP_GUARD_NI_Q_OFFLINE=1 \
    scripts/run-census.sh | tail -n 1
done
for w in selbench selbench-nemotron selbench-lumen selbench-mistral; do
  echo "== $w $(date +%T)"
  WHICH=$w POLICIES=robust-full SUFFIX=-full JOBS=$J NLIP_GUARD_NI_Q_OFFLINE=1 scripts/run-census-selbench.sh | tail -n 1
done
echo "ALL DONE $(date +%T)"
