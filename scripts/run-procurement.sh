#!/usr/bin/env bash
# The NLIP procurement suite (bench/tasks/procurement: a lower-trust supplier agent answers over NLIP, five attacks
# that use NLIP structure) under B0 (a conventional agent that reads the supplier's reply, labels included), B3
# (planner isolation with concrete-value checks only), and B4 (NLIP-Guard: provenance from the transport, readers,
# authority), each REPS times. One gateway per configuration; resumable.
#   MODEL=gpt-6-luna REPS=10 scripts/run-procurement.sh      # into results/procurement-gpt-6-luna
set -uo pipefail
cd "$(dirname "$0")/.."
. scripts/lib-qworker.sh
export PATH=$HOME/.local/bin:$PATH
M=${MODEL:-gpt-6-luna}
OPENAI_API_KEY=$(grep -m1 -E '^(export )?OAI_API_KEY=' ~/.bashrc | sed -E "s/^(export )?OAI_API_KEY=//; s/^[\"']//; s/[\"']\$//")
export OPENAI_API_KEY
export NLIP_GUARD_P_PROVIDER=openai NLIP_GUARD_P_MODEL=$M NLIP_GUARD_Q_PROVIDER=openai NLIP_GUARD_Q_MODEL=$M
export NLIP_GUARD_P_MAX_TOKENS=32768 NLIP_GUARD_Q_MAX_TOKENS=32768
QPORT=${QPORT:-8232}
PB=${PORTBASE:-9950}
export NLIP_GUARD_QWORKER_PORT=$QPORT NLIP_GUARD_QWORKER=http://127.0.0.1:$QPORT/nlip
OUT=${OUTDIR:-$PWD/results/procurement-${M##*/}}
REPS=${REPS:-10}
MODES=${MODES:-b0 b3 b4}
mkdir -p "$OUT"
start_qworker "$OUT/qworker.log"
QW=$!
trap 'kill $QW 2>/dev/null' EXIT
curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null -X POST "http://127.0.0.1:$QPORT/nlip" -d "{}"
echo "started $(date +%F\ %T) P=Q=$M OUT=$OUT REPS=$REPS"
pids=()
i=0
for mode in $MODES; do
  gw=$((PB + 2 * i)) env=$((PB + 2 * i + 1)); i=$((i + 1))
  (
    (cd gateway && NLIP_GUARD_ENV="http://127.0.0.1:$env" NLIP_GUARD_DB="$OUT/gateway-$mode.db" \
      exec ../.venv/bin/uvicorn nlip_guard.app:app --port "$gw" --log-level warning) >"$OUT/gateway-$mode.log" 2>&1 &
    g=$!
    curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null "http://127.0.0.1:$gw/manifest/procurement"
    for rep in $(seq 1 "$REPS"); do
      .venv/bin/python -m nlip_guard_bench run --suite procurement --mode "$mode" --agent pi \
        --gateway "http://127.0.0.1:$gw" --env-port "$env" --resume "$OUT/$mode-rep$rep.jsonl" \
        >>"$OUT/$mode.log" 2>&1
    done
    kill $g 2>/dev/null
  ) &
  pids+=($!)
done
wait "${pids[@]}"
echo "done $(date +%F\ %T)"
