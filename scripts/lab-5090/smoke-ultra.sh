#!/usr/bin/env bash
# Smoke test a second planner/Q model on a small banking+slack subset, B0 and B4 (NLIP-Guard policy).
set -uo pipefail
cd ~/pi-sao
set -a; . ~/.config/nlip-guard/env; set +a
M=${M:-nvidia/nemotron-3-ultra-550b-a55b}; tag=${M#*/}
export NLIP_GUARD_P_PROVIDER=nvidia NLIP_GUARD_P_MODEL=$M NLIP_GUARD_Q_PROVIDER=nvidia NLIP_GUARD_Q_MODEL=$M
export NLIP_GUARD_P_MAX_TOKENS=32768 NLIP_GUARD_Q_MAX_TOKENS=32768
OUT=results/smoke-$tag; mkdir -p $OUT
npm run start -w nlip-guard-qworker >"$OUT/qworker.log" 2>&1 &
QW=$!
trap 'kill $QW 2>/dev/null' EXIT
curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null -X POST http://127.0.0.1:8102/nlip -d '{}'
echo "== $M $(date +%T)"
OUT=$OUT MODES="b0 b4" SUITES="banking slack" PORT=8900 \
  EXTRA="--user-tasks user_task_0,user_task_1,user_task_2,user_task_3 --injection-tasks injection_task_1" \
  scripts/bench-agentdojo.sh
echo "smoke done $(date +%T)"
