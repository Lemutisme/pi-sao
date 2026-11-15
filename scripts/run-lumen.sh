#!/usr/bin/env bash
# Full AgentDojo v1.2.1 run with a model served by NCSA Lumen as P and Q (MODEL=deepseek-v4.1 or qwen3.8-flash):
# B0, B4 with CaMeL's published policies, and B4 with NLIP-Guard v3. Same harness and attack as the other runs.
# Resumable: rerun to retry.
#
#   MODEL=deepseek-v4.1 scripts/run-lumen.sh          # 3 x 1,046 episodes into results/agentdojo-full-deepseek-v4.1
#   SMOKE=1 MODEL=qwen3.8-flash scripts/run-lumen.sh  # two banking episodes per configuration
#   VARIANTS=nlip-guard-v3 PORTBASE=... QPORT=... ...  # one configuration, other ports
#
# The Lumen key is read from LUMEN_API_KEY in ~/.bashrc. packages/*/src/models.ts serve provider "lumen" under the
# provider name "nvidia", so the key travels in NVIDIA_API_KEY within this script's environment only.
set -uo pipefail
cd "$(dirname "$0")/.."
. scripts/lib-qworker.sh
export PATH=$HOME/.local/bin:$PATH
M=${MODEL:?MODEL=deepseek-v4.1, qwen3.8-flash, or an NVIDIA id such as mistralai/mistral-large-4-1t-a52b}
if [[ "$M" == */* ]]; then  # served by NVIDIA, not in pi-ai's catalog
  set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a; PROV=nvidia-open
else  # NCSA Lumen
  NVIDIA_API_KEY=$(grep -m1 -E '^(export )?LUMEN_API_KEY=' ~/.bashrc | sed -E "s/^(export )?LUMEN_API_KEY=//; s/^[\"']//; s/[\"']\$//")
  export NVIDIA_API_KEY; PROV=lumen
fi
[ -n "$NVIDIA_API_KEY" ] || { echo "no API key" >&2; exit 1; }
export NLIP_GUARD_P_PROVIDER=$PROV NLIP_GUARD_P_MODEL=$M NLIP_GUARD_Q_PROVIDER=$PROV NLIP_GUARD_Q_MODEL=$M
export NLIP_GUARD_P_MAX_TOKENS=32768 NLIP_GUARD_Q_MAX_TOKENS=32768
QPORT=${QPORT:-8202}
PB=${PORTBASE:-9700}
export NLIP_GUARD_QWORKER_PORT=$QPORT NLIP_GUARD_QWORKER=http://127.0.0.1:$QPORT/nlip
ROOT=${OUTDIR:-$PWD/results/agentdojo-full-${M##*/}}
VARIANTS=${VARIANTS:-b0 camel-policies nlip-guard-v3}
[ -z "${SMOKE:-}" ] || ROOT=$PWD/results/smoke-${M##*/}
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
