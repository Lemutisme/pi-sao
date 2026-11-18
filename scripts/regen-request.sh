#!/usr/bin/env bash
# Regenerate every result that depends on the robust-request policy (request designation, with designation by
# value since 2026-11-18), one step at a time and offline over the Q cache.
set -uo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
V=results/ni/v3b
for w in nemotron luna deepseek qwen; do
  rm -f results/ni/census/census-$w-request.jsonl
  echo "== census $w $(date +%T)"; WHICH=$w POLICIES=robust-request SUFFIX=-request JOBS=16 NLIP_GUARD_NI_Q_OFFLINE=1 scripts/run-census.sh | tail -n 1
done
for w in selbench selbench-nemotron; do
  rm -f results/ni/census/census-$w-request.jsonl
  echo "== census $w $(date +%T)"; WHICH=$w POLICIES=robust-request SUFFIX=-request JOBS=16 NLIP_GUARD_NI_Q_OFFLINE=1 scripts/run-census-selbench.sh | tail -n 1
done
for w in nemotron luna deepseek qwen; do  # the targeted worlds
  [ -f results/ni/census/census-$w-exact.jsonl ] || continue
  echo "== targeted census $w $(date +%T)"
  .venv/bin/python - "$w" <<'PY'
import json, sys
w = sys.argv[1]
p = f"results/ni/census/census-{w}-exact.jsonl"
rows = [json.loads(l) for l in open(p)]
for r in rows:
    r["policies"].pop("robust-request", None)
open(p, "w").writelines(json.dumps(r) + "\n" for r in rows)
PY
  WHICH=$w POLICIES=robust-request SUFFIX=-exact-request NLIP_GUARD_CENSUS_WORLDS=exact JOBS=16 NLIP_GUARD_NI_Q_OFFLINE=1 \
    scripts/run-census.sh | tail -n 1
done
echo "== request four-run $(date +%T)"
NLIP_GUARD_NI_Q_OFFLINE=fallback .venv/bin/python scripts/oracle/request_four_run.py $V/request-four-run.jsonl \
  $(find results/agentdojo-full-v2 -name 'b4-*.jsonl') --policies camel,robust-membership,robust-request,label-sound --jobs 16 \
  2>&1 | grep -v -E "Warning|Pydantic|return self|^\s*$" | tail -n 4
echo "== records four-run $(date +%T)"
NLIP_GUARD_NI_Q_OFFLINE=fallback NLIP_GUARD_NI_FOUR_RUN=1 NLIP_GUARD_NI_V1_FLOWS=scripts/oracle/agentdojo_flows_v1.py \
  .venv/bin/python -m nlip_guard_bench ni $(find results/agentdojo-full-v2 -name 'b4-*.jsonl') --policies robust-request \
  --out $V/ni-four-run-request.jsonl --jobs 10 2>&1 | grep -E "^\| robust-request \| all"
echo "== regressions $(date +%T)"
NLIP_GUARD_NI_Q_OFFLINE=1 .venv/bin/python scripts/oracle/utility_regression.py 'results/agentdojo-full-v3b/**/b4-*.jsonl' \
  robust-membership robust-request $V/regression-v3-vs-request.jsonl 12 2>&1 | grep -A3 "tasks:"
NLIP_GUARD_NI_Q_OFFLINE=1 NLIP_GUARD_Q_MODEL=openai/gpt-6-luna .venv/bin/python scripts/oracle/utility_regression.py \
  'results/agentdojo-full-luna-v3b/**/b4-*.jsonl' robust-membership robust-request $V/regression-v3-vs-request-luna.jsonl 12 \
  2>&1 | grep -A3 "tasks:"
NLIP_GUARD_NI_Q_OFFLINE=1 .venv/bin/python scripts/oracle/utility_gate.py scripts/oracle/utility-baseline.json 2>&1 | grep "programs under"
echo "all done $(date +%T)"
