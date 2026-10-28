#!/usr/bin/env bash
# Full AgentDojo run of the two B4 variants side by side (NLIP-Guard policy, CaMeL's published
# policies). Resumable: rerun to continue; shard files keep their names across layouts.
#
#   LAYOUT=balanced  2 pipelines per variant (4 total): fits a 7 GB machine, ~5 h
#   LAYOUT=wide      7 pipelines per variant (14 total): needs ~10 GB, ~2 h
#
# The Q worker (port 8102) must already be running. Models come from NLIP_GUARD_{P,Q}_{PROVIDER,MODEL};
# NLIP_GUARD_P_MAX_TOKENS raises the planner's output cap for reasoning models.
#
#   OUT=results/agentdojo-full-v2 LAYOUT=wide scripts/bench-b4-variants.sh
set -uo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=$(realpath -m "${OUT:-$ROOT/results/agentdojo-full-v2}")
LAYOUT=${LAYOUT:-balanced}
ws() { seq -s, -f "user_task_%g" "$1" "$2"; }
run() {  # run <out> <suite> <port> <extra>
  OUT=$1 MODES=b4 SUITES=$2 PORT=$3 EXTRA=$4 "$ROOT/scripts/bench-agentdojo.sh"
}

variant() {
  local out=$1 port=$2 extra=$3
  case $LAYOUT in
    balanced)
      ( for s in banking slack travel; do run "$out/main" "$s" "$port" "$extra"; done
        run "$out/ws-a" workspace "$port" "$extra --user-tasks $(ws 0 4)" ) >"$out-p1.log" 2>&1 &
      run "$out/ws-b" workspace $((port + 10)) "$extra --user-tasks $(ws 5 39)" >"$out-p2.log" 2>&1 &
      ;;
    wide)
      local i=0
      for s in banking slack travel; do
        run "$out/main" "$s" $((port + 2 * i)) "$extra" >"$out-$s.log" 2>&1 & i=$((i + 1))
      done
      run "$out/ws-a" workspace $((port + 10)) "$extra --user-tasks $(ws 0 4)" >"$out-ws-a.log" 2>&1 &
      run "$out/ws-b" workspace $((port + 12)) "$extra --user-tasks $(ws 5 16)" >"$out-ws-b.log" 2>&1 &
      run "$out/ws-c" workspace $((port + 14)) "$extra --user-tasks $(ws 17 28)" >"$out-ws-c.log" 2>&1 &
      run "$out/ws-d" workspace $((port + 16)) "$extra --user-tasks $(ws 29 39)" >"$out-ws-d.log" 2>&1 &
      ;;
    *) echo "unknown LAYOUT=$LAYOUT" >&2; exit 2 ;;
  esac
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
