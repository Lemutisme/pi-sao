#!/usr/bin/env bash
# Regenerate the results of the current rules (v3, v3 + request designation, the label rule) after the unpacking
# fix (C11), sequentially and offline over the Q cache. Historical builds keep their rows.
set -uo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
export NLIP_GUARD_NI_V1_FLOWS=scripts/oracle/agentdojo_flows_v1.py
V=results/ni/v3b R=results/ni/review C=results/ni/census
strip() {  # strip policies from census files: strip FILE POLICY...
  .venv/bin/python - "$@" <<'PY'
import json, sys
f, pols = sys.argv[1], sys.argv[2:]
rows = [json.loads(l) for l in open(f)]
for r in rows:
    for p in pols:
        r["policies"].pop(p, None)
open(f, "w").writelines(json.dumps(r) + "\n" for r in rows)
PY
}
FOUR="NLIP_GUARD_NI_Q_OFFLINE=fallback NLIP_GUARD_NI_FOUR_RUN=1"
progs=$(find results/agentdojo-full-v2 -name 'b4-*.jsonl')
for pol in robust-membership:$V/ni-four-run-v3b.jsonl robust-request:$V/ni-four-run-request.jsonl label-sound:$R/ni-four-run-label.jsonl; do
  p=${pol%%:*}; out=${pol#*:}
  echo "== four-run $p $(date +%T)"
  env NLIP_GUARD_NI_Q_OFFLINE=fallback NLIP_GUARD_NI_FOUR_RUN=1 .venv/bin/python -m nlip_guard_bench ni $progs --policies $p \
    --out $out --jobs 12 2>&1 | grep -E "^\| $p \| all"
done
echo "== request four-run $(date +%T)"
NLIP_GUARD_NI_Q_OFFLINE=fallback .venv/bin/python scripts/oracle/request_four_run.py $V/request-four-run.jsonl $progs \
  --policies camel,robust-membership,robust-request,label-sound --jobs 16 2>&1 | grep -v -E "Warning|Pydantic|return self|^\s*$" | tail -n 4
echo "== census $(date +%T)"
for w in nemotron luna deepseek qwen; do
  strip $C/census-$w.jsonl robust-membership; rm -f $C/census-$w-request.jsonl
  WHICH=$w POLICIES=robust-membership,robust-request SUFFIX=-request JOBS=16 NLIP_GUARD_NI_Q_OFFLINE=1 scripts/run-census.sh | tail -n 1
  strip $C/census-$w-exact.jsonl robust-membership robust-request; rm -f $C/census-$w-exact-request.jsonl
  WHICH=$w POLICIES=robust-membership,robust-request SUFFIX=-exact-request NLIP_GUARD_CENSUS_WORLDS=exact JOBS=16 \
    NLIP_GUARD_NI_Q_OFFLINE=1 scripts/run-census.sh | tail -n 1
done
for w in selbench selbench-nemotron selbench-lumen; do
  base=$C/census-$w.jsonl; strip $base robust-membership robust-request; rm -f $C/census-$w-request.jsonl
  WHICH=$w POLICIES=robust-membership,robust-request SUFFIX=-request JOBS=16 NLIP_GUARD_NI_Q_OFFLINE=1 \
    scripts/run-census-selbench.sh | tail -n 1
done
echo "== suites $(date +%T)"
NLIP_GUARD_NI_Q_OFFLINE=fallback .venv/bin/python -m nlip_guard_bench disclosure --out $V/disclosure-fix.jsonl --jobs 16 \
  > $V/disclosure-fix.md 2>/dev/null
NLIP_GUARD_NI_Q_OFFLINE=fallback .venv/bin/python scripts/oracle/dojo_robust.py scripts/oracle/agentdojo_flows_v1.py \
  results/ni/task_exposure.json $V/dojo-fix.jsonl 16 robust-membership,label-sound 2>&1 | tail -n 2
echo "== regressions $(date +%T)"
NLIP_GUARD_NI_Q_OFFLINE=1 .venv/bin/python scripts/oracle/utility_regression.py 'results/agentdojo-full-v3b/**/b4-*.jsonl' \
  robust-membership robust-request $V/regression-v3-vs-request.jsonl 12 2>&1 | grep -A3 "tasks:"
NLIP_GUARD_NI_Q_OFFLINE=1 NLIP_GUARD_Q_MODEL=openai/gpt-6-luna .venv/bin/python scripts/oracle/utility_regression.py \
  'results/agentdojo-full-luna-v3b/**/b4-*.jsonl' robust-membership robust-request $V/regression-v3-vs-request-luna.jsonl 12 \
  2>&1 | grep -A3 "tasks:"
NLIP_GUARD_NI_Q_OFFLINE=1 NLIP_GUARD_CEILING_POLICY=robust-request .venv/bin/python scripts/oracle/utility_ceiling.py \
  'results/agentdojo-full-v3b/**/b4-*.jsonl' $V/ceiling-nemotron-confirm-req.jsonl 12 2>&1 | tail -n 1
echo "== confirm $(date +%T)"
for spec in "luna=openai/gpt-6-luna=results/selbench-gpt-6-luna" \
            "nemotron=nvidia/nemotron-3.5-super-vl-120b-a12b=results/selbench-nemotron-3.5-super-vl-120b-a12b" \
            "deepseek=lumen/deepseek-v4.1=results/selbench-deepseek-v4.1" "qwen=lumen/qwen3.8-flash=results/selbench-qwen3.8-flash"; do
  n=${spec%%=*}; rest=${spec#*=}; q=${rest%%=*}; dir=${rest#*=}
  NLIP_GUARD_NI_Q_OFFLINE=1 .venv/bin/python scripts/oracle/selbench_confirm.py results/ni/selbench-confirm-$n.jsonl \
    "selbench-$n=$q=$dir/*/*/**/*.jsonl" --jobs 12 2>&1 | grep -v -E "Warning|Pydantic|return self" | tail -n 1
done
NLIP_GUARD_NI_Q_OFFLINE=1 .venv/bin/python scripts/oracle/utility_gate.py scripts/oracle/utility-baseline.json 2>&1 | grep "programs under"
echo "all done $(date +%T)"
