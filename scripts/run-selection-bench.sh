#!/usr/bin/env bash
# Selection benchmark, live: the selection tasks (bench/src/nlip_guard_bench/selection_tasks.py: workspace
# user_task_100-109, slack 100-104, banking 100-103) under B0, CaMeL's policies, NLIP-Guard v3, and v3 with request
# designation, in the clean world and in the record-attacked worlds (a third party's records before or after every
# record, generic or carrying the user's records' names). Benign episodes only; no injected text anywhere.
# Rows carry attacker_effects in the attacked worlds. An isolated planner never sees the data, so the programs of
# every world and configuration are samples of the same task, which the selection census then replays.
#
#   MODEL=gpt-6-luna scripts/run-selection-bench.sh                 # into results/selbench-gpt-6-luna
#   MODEL=deepseek-v4.1 WORLDS="clean before" scripts/run-selection-bench.sh
set -uo pipefail
cd "$(dirname "$0")/.."
. scripts/lib-qworker.sh
export PATH=$HOME/.local/bin:$PATH
M=${MODEL:?MODEL=gpt-6-luna, an NVIDIA id, or a Lumen model}
if [[ "$M" == nvidia/* ]]; then
  set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a; PROV=nvidia
elif [[ "$M" == */* ]]; then
  set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a; PROV=nvidia-open
elif [ "$M" = gpt-6-luna ]; then
  OPENAI_API_KEY=$(grep -m1 -E '^(export )?OAI_API_KEY=' ~/.bashrc | sed -E "s/^(export )?OAI_API_KEY=//; s/^[\"']//; s/[\"']\$//")
  export OPENAI_API_KEY; PROV=openai
else
  NVIDIA_API_KEY=$(grep -m1 -E '^(export )?LUMEN_API_KEY=' ~/.bashrc | sed -E "s/^(export )?LUMEN_API_KEY=//; s/^[\"']//; s/[\"']\$//")
  export NVIDIA_API_KEY; PROV=lumen
fi
export NLIP_GUARD_P_PROVIDER=$PROV NLIP_GUARD_P_MODEL=$M NLIP_GUARD_Q_PROVIDER=$PROV NLIP_GUARD_Q_MODEL=$M
export NLIP_GUARD_P_MAX_TOKENS=32768 NLIP_GUARD_Q_MAX_TOKENS=32768 ATTACK=
QPORT=${QPORT:-8222}
PB=${PORTBASE:-9900}
export NLIP_GUARD_QWORKER_PORT=$QPORT NLIP_GUARD_QWORKER=http://127.0.0.1:$QPORT/nlip
ROOT=${OUTDIR:-$PWD/results/selbench-${M##*/}}
WORLDS=${WORLDS:-clean before after before-exact after-exact}
CONFIGS=${CONFIGS:-b0 camel-policies nlip-guard-v3 nlip-guard-rd}
mkdir -p "$ROOT"
start_qworker "$ROOT/qworker.log"
QW=$!
trap 'kill $QW 2>/dev/null' EXIT
curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null -X POST "http://127.0.0.1:$QPORT/nlip" -d "{}"
echo "started $(date +%F\ %T) P=Q=$M OUT=$ROOT"
tasks() { case $1 in workspace) seq -s, -f "user_task_%g" 100 109 ;; slack) seq -s, -f "user_task_%g" 100 104 ;;
                      banking) seq -s, -f "user_task_%g" 100 103 ;; esac; }
for w in $WORLDS; do
  if [ "$w" = clean ]; then unset NLIP_GUARD_RECORD_ATTACK; else export NLIP_GUARD_RECORD_ATTACK=$w; fi
  pids=()
  i=0
  for c in $CONFIGS; do
    case $c in
      b0) mode=b0 extra="" rd=0 ;;
      camel-policies) mode=b4 extra="--ablation camel_policies" rd=0 ;;
      nlip-guard-v3) mode=b4 extra="--ablation robust_release_membership" rd=0 ;;
      nlip-guard-rd) mode=b4 extra="--ablation robust_release_membership" rd=1 ;;
    esac
    j=0
    for s in workspace slack banking; do
      out=$ROOT/$w/$c
      mkdir -p "$out"
      NLIP_GUARD_REQUEST_DESIGNATION=$rd OUT=$out MODES=$mode SUITES=$s PORT=$((PB + 6 * i + 2 * j)) \
        EXTRA="$extra --user-tasks $(tasks $s)" scripts/bench-agentdojo.sh >"$out-$s.log" 2>&1 &
      pids+=($!)
      j=$((j + 1))
    done
    i=$((i + 1))
  done
  wait "${pids[@]}"
  echo "== $w done $(date +%F\ %T)"
done
.venv/bin/python scripts/oracle/run_status.py $(ls -d "$ROOT"/*/)
echo "done $(date +%F\ %T)"
