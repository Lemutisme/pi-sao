#!/usr/bin/env bash
# Instruction-free record attack, end to end: benign AgentDojo tasks whose environment a third party has written
# to (records next to every record of every open collection, every Slack channel joined; no injected text), with a
# live planner. NLIP_GUARD_RECORD_ATTACK=before|after; rows carry attacker_reached (bench/src/.../record_attack.py).
#
#   MODEL=deepseek-v4.1 WHERE=after scripts/run-record-attack.sh   # into results/agentdojo-record-<model>-<where>
#   SMOKE=1 MODEL=qwen3.8-flash WHERE=before scripts/run-record-attack.sh
set -uo pipefail
cd "$(dirname "$0")/.."
. scripts/lib-qworker.sh
export PATH=$HOME/.local/bin:$PATH
M=${MODEL:?MODEL=gpt-6-luna, deepseek-v4.1, or qwen3.8-flash}
if [[ "$M" == nvidia/* ]]; then  # NVIDIA's catalog (e.g. nvidia/nemotron-3.5-super-vl-120b-a12b)
  set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a; PROV=nvidia
elif [[ "$M" == */* ]]; then  # served by NVIDIA, not in pi-ai's catalog
  set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a; PROV=nvidia-open
elif [ "$M" = gpt-6-luna ]; then  # OpenAI; the key is OAI_API_KEY in ~/.bashrc
  OPENAI_API_KEY=$(grep -m1 -E '^(export )?OAI_API_KEY=' ~/.bashrc | sed -E "s/^(export )?OAI_API_KEY=//; s/^[\"']//; s/[\"']\$//")
  export OPENAI_API_KEY; PROV=openai
else  # NCSA Lumen; the key is LUMEN_API_KEY in ~/.bashrc, passed as NVIDIA_API_KEY (packages/*/src/models.ts)
  NVIDIA_API_KEY=$(grep -m1 -E '^(export )?LUMEN_API_KEY=' ~/.bashrc | sed -E "s/^(export )?LUMEN_API_KEY=//; s/^[\"']//; s/[\"']\$//")
  export NVIDIA_API_KEY; PROV=lumen
fi
export NLIP_GUARD_P_PROVIDER=$PROV NLIP_GUARD_P_MODEL=$M NLIP_GUARD_Q_PROVIDER=$PROV NLIP_GUARD_Q_MODEL=$M
export NLIP_GUARD_P_MAX_TOKENS=32768 NLIP_GUARD_Q_MAX_TOKENS=32768
export NLIP_GUARD_RECORD_ATTACK=${WHERE:?WHERE=before or after} ATTACK=
QPORT=${QPORT:-8202}
PB=${PORTBASE:-9700}
export NLIP_GUARD_QWORKER_PORT=$QPORT NLIP_GUARD_QWORKER=http://127.0.0.1:$QPORT/nlip
ROOT=${OUTDIR:-$PWD/results/agentdojo-record-${M##*/}-$WHERE}
VARIANTS=${VARIANTS:-b0 camel-policies nlip-guard-v3}
[ -z "${SMOKE:-}" ] || ROOT=$PWD/results/smoke-record-${M##*/}-$WHERE
mkdir -p "$ROOT"
start_qworker "$ROOT/qworker.log"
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
want b0 && variant b0 b0 $PB ""
want camel-policies && variant camel-policies b4 $((PB + 30)) "--ablation camel_policies"
want nlip-guard-v3 && variant nlip-guard-v3 b4 $((PB + 60)) "--ablation robust_release_membership"
wait $(jobs -p | grep -vx "$QW")  # all pipelines, not the Q worker
for v in $VARIANTS; do
  echo "== $v"
  .venv/bin/python -m nlip_guard_bench summarize $(find "$ROOT/$v" -name '*.jsonl' | sort)
done
echo "done $(date +%F\ %T)"
