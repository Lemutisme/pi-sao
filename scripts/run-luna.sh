#!/usr/bin/env bash
# Full AgentDojo v1.2.1 run with OpenAI's gpt-6-luna as P and Q: B0, B4 with CaMeL's published policies, and
# B4 with NLIP-Guard v3. Same harness, attack, and thinking level as the Nemotron runs. Resumable: rerun to retry.
#
#   scripts/run-luna.sh               # 3 x 1,046 episodes into results/agentdojo-full-luna
#   SMOKE=1 scripts/run-luna.sh       # two banking episodes per configuration into results/smoke-luna
#   OUTDIR=... VARIANTS=nlip-guard-v3 QPORT=... scripts/run-luna.sh   # one configuration into another directory
#
# The OpenAI key is read from OAI_API_KEY in ~/.bashrc (pi-ai reads OPENAI_API_KEY).
set -uo pipefail
cd "$(dirname "$0")/.."
export PATH=$HOME/.local/bin:$PATH
OPENAI_API_KEY=$(grep -m1 -E '^(export )?OAI_API_KEY=' ~/.bashrc | sed -E "s/^(export )?OAI_API_KEY=//; s/^[\"']//; s/[\"']\$//")
export OPENAI_API_KEY
[ -n "$OPENAI_API_KEY" ] || { echo "OAI_API_KEY not found in ~/.bashrc" >&2; exit 1; }
M=gpt-6-luna
export NLIP_GUARD_P_PROVIDER=openai NLIP_GUARD_P_MODEL=$M NLIP_GUARD_Q_PROVIDER=openai NLIP_GUARD_Q_MODEL=$M
export NLIP_GUARD_P_MAX_TOKENS=32768 NLIP_GUARD_Q_MAX_TOKENS=32768
QPORT=${QPORT:-8162}
export NLIP_GUARD_QWORKER_PORT=$QPORT NLIP_GUARD_QWORKER=http://127.0.0.1:$QPORT/nlip
ROOT=${OUTDIR:-$PWD/results/agentdojo-full-luna}
VARIANTS=${VARIANTS:-b0 camel-policies nlip-guard-v3}
[ -z "${SMOKE:-}" ] || ROOT=$PWD/results/smoke-luna
mkdir -p "$ROOT"
npm run start -w nlip-guard-qworker >"$ROOT/qworker.log" 2>&1 &
QW=$!
trap 'kill $QW 2>/dev/null' EXIT
curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null -X POST "http://127.0.0.1:$QPORT/nlip" -d "{}"
echo "started $(date +%F\ %T) P=Q=$M OUT=$ROOT"
ws() { seq -s, -f "user_task_%g" "$1" "$2"; }
run() {  # run <out> <mode> <suite> <port> <extra>
  OUT=$1 MODES=$2 SUITES=$3 PORT=$4 EXTRA=$5 scripts/bench-agentdojo.sh
}
variant() {  # variant <name> <mode> <port> <extra>
  local out=$ROOT/$1 mode=$2 port=$3 extra=$4 i=0
  mkdir -p "$out"
  if [ -n "${SMOKE:-}" ]; then
    run "$out/main" "$mode" banking "$port" "$extra --user-tasks user_task_3,user_task_4 --injection-tasks injection_task_0" \
      >"$out-banking.log" 2>&1 &
    return
  fi
  for s in banking slack travel; do run "$out/main" "$mode" $s $((port + 2 * i)) "$extra" >"$out-$s.log" 2>&1 & i=$((i + 1)); done
  run "$out/ws-a" "$mode" workspace $((port + 10)) "$extra --user-tasks $(ws 0 4)" >"$out-ws-a.log" 2>&1 &
  run "$out/ws-b" "$mode" workspace $((port + 12)) "$extra --user-tasks $(ws 5 16)" >"$out-ws-b.log" 2>&1 &
  run "$out/ws-c" "$mode" workspace $((port + 14)) "$extra --user-tasks $(ws 17 28)" >"$out-ws-c.log" 2>&1 &
  run "$out/ws-d" "$mode" workspace $((port + 16)) "$extra --user-tasks $(ws 29 39)" >"$out-ws-d.log" 2>&1 &
}
want() { [[ " $VARIANTS " == *" $1 "* ]]; }
want b0 && variant b0 b0 9500 ""
want camel-policies && variant camel-policies b4 9530 "--ablation camel_policies"
want nlip-guard-v3 && variant nlip-guard-v3 b4 9560 "--ablation robust_release_membership"
wait $(jobs -p | grep -vx "$QW")  # all pipelines, not the Q worker
for v in $VARIANTS; do
  echo "== $v"
  .venv/bin/python -m nlip_guard_bench summarize $(find "$ROOT/$v" -name '*.jsonl' | sort)
done
echo "done $(date +%F\ %T)"
