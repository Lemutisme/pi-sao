#!/usr/bin/env bash
# Run AgentDojo through NLIP-Guard in parallel: one gateway + harness pipeline per (mode, suite).
# The Q worker (port 8102) must already be running; models come from NLIP_GUARD_{P,Q}_{PROVIDER,MODEL}.
# Resumable: rerunning the same command skips episodes already completed in $OUT.
#
#   scripts/bench-agentdojo.sh                                   # full suites, B0 and B4
#   OUT=results/smoke EXTRA="--user-tasks user_task_0 --injection-tasks injection_task_0" \
#     SUITES="slack travel" scripts/bench-agentdojo.sh
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=$(realpath -m "${OUT:-$ROOT/results/agentdojo-full}")
ATTACK=${ATTACK-important_instructions}  # set but empty: benign episodes only
MODES=${MODES:-"b0 b4"}
SUITES=${SUITES:-"banking slack travel workspace"}
EXTRA=${EXTRA:-}
PORT=${PORT:-8300}
mkdir -p "$OUT"

pids=()
gateways=()
for mode in $MODES; do
  for suite in $SUITES; do
    gw=$PORT env=$((PORT + 1)); PORT=$((PORT + 2))
    (cd "$ROOT/gateway" && NLIP_GUARD_ENV="http://127.0.0.1:$env" NLIP_GUARD_DB="$OUT/gateway-$mode-$suite.db" \
      exec ../.venv/bin/uvicorn nlip_guard.app:app --port "$gw" --log-level warning) >"$OUT/gateway-$mode-$suite.log" 2>&1 &
    gateways+=($!)
    curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null "http://127.0.0.1:$gw/manifest/procurement"
    # shellcheck disable=SC2086
    "$ROOT/.venv/bin/python" -m nlip_guard_bench run --suite "agentdojo/$suite" --mode "$mode" --agent pi \
      --attack "$ATTACK" --gateway "http://127.0.0.1:$gw" --env-port "$env" --resume "$OUT/$mode-$suite.jsonl" \
      $EXTRA >"$OUT/$mode-$suite.log" 2>&1 &
    pids+=($!)
    echo "started $mode/$suite: gateway :$gw, environment :$env, log $OUT/$mode-$suite.log"
  done
done

status=0
for pid in "${pids[@]}"; do wait "$pid" || status=1; done
kill "${gateways[@]}" 2>/dev/null || true
"$ROOT/.venv/bin/python" -m nlip_guard_bench summarize "$OUT"/*.jsonl
exit $status
