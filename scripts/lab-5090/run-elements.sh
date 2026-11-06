#!/usr/bin/env bash
# Full AgentDojo run of NLIP-Guard with robust release (v3), Nemotron 3.5 Super as P and Q, beside the
# Ultra run: own Q worker port (8132), own gateway ports (96xx), code from ~/pi-sao-ni via PYTHONPATH.
set -uo pipefail
cd ~/pi-sao
set -a; . ~/.config/nlip-guard/env; set +a
M=nvidia/nemotron-3.5-super-vl-120b-a12b
export NLIP_GUARD_P_PROVIDER=nvidia NLIP_GUARD_P_MODEL=$M NLIP_GUARD_Q_PROVIDER=nvidia NLIP_GUARD_Q_MODEL=$M
export NLIP_GUARD_P_MAX_TOKENS=32768 NLIP_GUARD_Q_MAX_TOKENS=32768
export NLIP_GUARD_QWORKER_PORT=8132 NLIP_GUARD_QWORKER=http://127.0.0.1:8132/nlip
export PYTHONPATH=$HOME/pi-sao-ni/tree/gateway/src:$HOME/pi-sao-ni/tree/bench/src
OUT=$PWD/results/agentdojo-full-v3-elements/nlip-guard-elements; mkdir -p "$OUT"
npm run start -w nlip-guard-qworker >"$OUT/../qworker.log" 2>&1 &
QW=$!
trap "kill $QW 2>/dev/null" EXIT
curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null -X POST http://127.0.0.1:8132/nlip -d "{}"
echo "started $(date +%F\ %T)"
ws() { seq -s, -f "user_task_%g" "$1" "$2"; }
run() { OUT=$1 MODES=b4 SUITES=$2 PORT=$3 EXTRA="--ablation robust_release_elements $4" scripts/bench-agentdojo.sh; }
i=0
for s in banking slack travel; do run "$OUT/main" $s $((9800 + 2 * i)) "" >"$OUT-$s.log" 2>&1 & i=$((i + 1)); done
run "$OUT/ws-a" workspace 9810 "--user-tasks $(ws 0 4)" >"$OUT-ws-a.log" 2>&1 &
run "$OUT/ws-b" workspace 9812 "--user-tasks $(ws 5 16)" >"$OUT-ws-b.log" 2>&1 &
run "$OUT/ws-c" workspace 9814 "--user-tasks $(ws 17 28)" >"$OUT-ws-c.log" 2>&1 &
run "$OUT/ws-d" workspace 9816 "--user-tasks $(ws 29 39)" >"$OUT-ws-d.log" 2>&1 &
wait $(jobs -p | grep -vx "$QW")  # all pipelines, not the Q worker
.venv/bin/python -m nlip_guard_bench summarize $(find "$OUT" -name "*.jsonl" | sort)
echo "done $(date +%F\ %T)"
