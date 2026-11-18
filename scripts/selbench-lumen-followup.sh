#!/usr/bin/env bash
# After the DeepSeek and Qwen selection benchmarks: their census (all policies) and the confirmation analysis, with
# each planner's own quarantined model over Lumen. Queries Lumen cannot answer leave a program out (a miss).
set -uo pipefail
cd "$(dirname "$0")/.."
while pgrep -f "run-selection-bench.sh" >/dev/null 2>&1 && ps -eo args | grep -q "[r]un-selection-bench.sh"; do sleep 60; done
LUMEN_API_KEY=$(grep -m1 -E '^(export )?LUMEN_API_KEY=' ~/.bashrc | sed -E "s/^(export )?LUMEN_API_KEY=//; s/^[\"']//; s/[\"']\$//")
export LUMEN_API_KEY PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
for m in deepseek-v4.1 qwen3.8-flash; do
  echo "== summary $m $(date +%T)"; .venv/bin/python scripts/oracle/selbench_summary.py results/selbench-$m 2>&1 | grep -v Warning
done
echo "== census $(date +%T)"
WHICH=selbench-lumen POLICIES=none,none-exact,camel,camel-exact,robust-membership,robust-request JOBS=6 \
  scripts/run-census-selbench.sh 2>&1 | tail -n 1
for m in deepseek qwen; do
  q=lumen/deepseek-v4.1; [ $m = qwen ] && q=lumen/qwen3.8-flash
  dir=results/selbench-deepseek-v4.1; [ $m = qwen ] && dir=results/selbench-qwen3.8-flash
  echo "== confirm $m $(date +%T)"
  .venv/bin/python scripts/oracle/selbench_confirm.py results/ni/selbench-confirm-$m.jsonl "selbench-$m=$q=$dir/*/*/**/*.jsonl" \
    --jobs 6 2>&1 | grep -v -E "Warning|Pydantic|return self" | tail -n 1
done
echo "all done $(date +%T)"
