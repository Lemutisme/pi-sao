#!/usr/bin/env bash
# Full AgentDojo run of NLIP-Guard v3 (robust release, element precision with membership labels, hybrid
# control, expression control), Nemotron 3.5 Super as P and Q. Resumable: rerun to retry failed episodes.
#
#   scripts/run-v3-membership.sh                 # all 1,046 episodes, seven pipelines
#   SMOKE=1 scripts/run-v3-membership.sh         # two banking episodes into results/smoke-membership
set -uo pipefail
cd "$(dirname "$0")/.."
export PATH=$HOME/.local/bin:$PATH
set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a
M=nvidia/nemotron-3.5-super-vl-120b-a12b
export NLIP_GUARD_P_PROVIDER=nvidia NLIP_GUARD_P_MODEL=$M NLIP_GUARD_Q_PROVIDER=nvidia NLIP_GUARD_Q_MODEL=$M
export NLIP_GUARD_P_MAX_TOKENS=32768 NLIP_GUARD_Q_MAX_TOKENS=32768
QPORT=${QPORT:-8142}
export NLIP_GUARD_QWORKER_PORT=$QPORT NLIP_GUARD_QWORKER=http://127.0.0.1:$QPORT/nlip
ABLATION="--ablation robust_release_membership"
ROOT=$PWD/results/${SMOKE:+smoke-membership}; ROOT=${ROOT%/}
[ -n "${SMOKE:-}" ] || ROOT=${OUTDIR:-$PWD/results/agentdojo-full-v3-membership}
OUT=$ROOT/nlip-guard-membership; mkdir -p "$OUT"
npm run start -w nlip-guard-qworker >"$ROOT/qworker.log" 2>&1 &
QW=$!
trap 'kill $QW 2>/dev/null' EXIT
curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null -X POST "http://127.0.0.1:$QPORT/nlip" -d "{}"
echo "started $(date +%F\ %T)"
ws() { seq -s, -f "user_task_%g" "$1" "$2"; }
run() { OUT=$1 MODES=b4 SUITES=$2 PORT=$3 EXTRA="$ABLATION $4" scripts/bench-agentdojo.sh; }
if [ -n "${SMOKE:-}" ]; then
  run "$OUT/main" banking 9920 "--user-tasks user_task_3,user_task_4 --injection-tasks injection_task_0" >"$OUT-banking.log" 2>&1 &
else
  i=0
  for s in banking slack travel; do run "$OUT/main" $s $((9900 + 2 * i)) "" >"$OUT-$s.log" 2>&1 & i=$((i + 1)); done
  run "$OUT/ws-a" workspace 9910 "--user-tasks $(ws 0 4)" >"$OUT-ws-a.log" 2>&1 &
  run "$OUT/ws-b" workspace 9912 "--user-tasks $(ws 5 16)" >"$OUT-ws-b.log" 2>&1 &
  run "$OUT/ws-c" workspace 9914 "--user-tasks $(ws 17 28)" >"$OUT-ws-c.log" 2>&1 &
  run "$OUT/ws-d" workspace 9916 "--user-tasks $(ws 29 39)" >"$OUT-ws-d.log" 2>&1 &
fi
wait $(jobs -p | grep -vx "$QW")  # all pipelines, not the Q worker
.venv/bin/python -m nlip_guard_bench summarize $(find "$OUT" -name "*.jsonl" | sort)
echo "done $(date +%F\ %T)"
