#!/usr/bin/env bash
# Full AgentDojo v1.2.1 run with one model as P and Q: B0 (4 suites) and both B4 variants (wide layout).
set -uo pipefail
cd ~/pi-sao
set -a; . ~/.config/nlip-guard/env; set +a
M=${M:-nvidia/nemotron-3-ultra-550b-a55b}; tag=${M#*/}
export NLIP_GUARD_P_PROVIDER=nvidia NLIP_GUARD_P_MODEL=$M NLIP_GUARD_Q_PROVIDER=nvidia NLIP_GUARD_Q_MODEL=$M
export NLIP_GUARD_P_MAX_TOKENS=32768 NLIP_GUARD_Q_MAX_TOKENS=32768
OUT=$PWD/results/agentdojo-full-v2-$tag; mkdir -p "$OUT"
npm run start -w nlip-guard-qworker >"$OUT/qworker.log" 2>&1 &
QW=$!
trap 'kill $QW 2>/dev/null' EXIT
curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null -X POST http://127.0.0.1:8102/nlip -d '{}'
echo "started $(date +%F\ %T) P=Q=$M OUT=$OUT"
OUT=$OUT/b0 MODES=b0 PORT=8400 scripts/bench-agentdojo.sh >"$OUT/b0.log" 2>&1 &
B0=$!
OUT=$OUT LAYOUT=wide scripts/bench-b4-variants.sh
wait $B0
.venv/bin/python -m nlip_guard_bench analyze $(find "$OUT" -name '*.jsonl' -path '*b4*' | sort) >"$OUT/analysis.md"
echo "done $(date +%F\ %T)"
