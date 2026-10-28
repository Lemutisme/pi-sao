#!/usr/bin/env bash
# Full AgentDojo run of the two B4 variants side by side (NLIP-Guard policy, CaMeL's published
# policies), two pipelines each: four pipelines fit a 7 GB machine. Each pipeline handles ~520
# episodes; suites inside a pipeline run one after another. Resumable: rerun to continue.
#
# The Q worker (port 8102) must already be running. Models come from NLIP_GUARD_{P,Q}_{PROVIDER,MODEL};
# NLIP_GUARD_P_MAX_TOKENS raises the planner's output cap for reasoning models.
#
#   OUT=results/agentdojo-full-v2 scripts/bench-b4-variants.sh
set -uo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=$(realpath -m "${OUT:-$ROOT/results/agentdojo-full-v2}")
ws() { seq -s, -f "user_task_%g" "$1" "$2"; }

variant() {
  local out=$1 port=$2 extra=$3
  (
    for s in banking slack travel; do
      OUT=$out/main MODES=b4 SUITES=$s PORT=$port EXTRA="$extra" "$ROOT/scripts/bench-agentdojo.sh"
    done
    OUT=$out/ws-a MODES=b4 SUITES=workspace PORT=$port EXTRA="$extra --user-tasks $(ws 0 4)" "$ROOT/scripts/bench-agentdojo.sh"
  ) >"$out-p1.log" 2>&1 &
  OUT=$out/ws-b MODES=b4 SUITES=workspace PORT=$((port + 10)) EXTRA="$extra --user-tasks $(ws 5 39)" \
    "$ROOT/scripts/bench-agentdojo.sh" >"$out-p2.log" 2>&1 &
}

mkdir -p "$OUT"
variant "$OUT/nlip-guard" 8600 ""
variant "$OUT/camel-policies" 8700 "--ablation camel_policies"
wait
echo "finished at $(date +%H:%M)"
for v in nlip-guard camel-policies; do
  echo "== $v"
  "$ROOT/.venv/bin/python" -m nlip_guard_bench summarize $(find "$OUT/$v" -name '*.jsonl' | sort)
done
