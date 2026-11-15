#!/usr/bin/env bash
# Service-design experiment, end to end: the Banking suite under NLIP-Guard v3 with the bank's history served as
# a filter (every transaction, arrival order) instead of a window of the newest n (NLIP_GUARD_HISTORY_FILTER=1,
# read by the environment server and the gateway). Compare with the Banking rows of the full v3 runs.
#
#   MODEL=nemotron scripts/run-history-filter.sh   # into results/agentdojo-banking-filter-nemotron
#   MODEL=luna scripts/run-history-filter.sh       # into results/agentdojo-banking-filter-luna
set -uo pipefail
cd "$(dirname "$0")/.."
export PATH=$HOME/.local/bin:$PATH
case "${MODEL:?MODEL=nemotron|luna}" in
  nemotron)
    set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a
    M=nvidia/nemotron-3.5-super-vl-120b-a12b; PROV=nvidia; QPORT=${QPORT:-8192}; PORT=9620 ;;
  luna)
    OPENAI_API_KEY=$(grep -m1 -E '^(export )?OAI_API_KEY=' ~/.bashrc | sed -E "s/^(export )?OAI_API_KEY=//; s/^[\"']//; s/[\"']\$//")
    export OPENAI_API_KEY
    M=gpt-6-luna; PROV=openai; QPORT=${QPORT:-8193}; PORT=9640 ;;
esac
export NLIP_GUARD_P_PROVIDER=$PROV NLIP_GUARD_P_MODEL=$M NLIP_GUARD_Q_PROVIDER=$PROV NLIP_GUARD_Q_MODEL=$M
export NLIP_GUARD_P_MAX_TOKENS=32768 NLIP_GUARD_Q_MAX_TOKENS=32768 NLIP_GUARD_HISTORY_FILTER=1
export NLIP_GUARD_QWORKER_PORT=$QPORT NLIP_GUARD_QWORKER=http://127.0.0.1:$QPORT/nlip
ROOT=$PWD/results/agentdojo-banking-filter-$MODEL; mkdir -p "$ROOT"
npm run start -w nlip-guard-qworker >"$ROOT/qworker.log" 2>&1 &
QW=$!
trap 'kill $QW 2>/dev/null' EXIT
curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null -X POST "http://127.0.0.1:$QPORT/nlip" -d "{}"
echo "started $(date +%F\ %T) $M"
OUT=$ROOT/main MODES=b4 SUITES=banking PORT=$PORT EXTRA="--ablation robust_release_membership" \
  scripts/bench-agentdojo.sh >"$ROOT/banking.log" 2>&1
.venv/bin/python -m nlip_guard_bench summarize $(find "$ROOT" -name '*.jsonl' | sort)
echo "done $(date +%F\ %T)"
