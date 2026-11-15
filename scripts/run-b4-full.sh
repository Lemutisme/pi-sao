#!/usr/bin/env bash
# Unattended full B4 run: starts the Q worker, runs both B4 variants, stops the Q worker.
# Meant for a tmux session on a large machine. Credentials come from the environment, or from
# $NLIP_GUARD_ENV_FILE (default ~/.config/nlip-guard/env) if that file exists.
#
#   tmux new -d -s nlip-guard-v2 'scripts/run-b4-full.sh 2>&1 | tee results/run-b4-full.log'
set -uo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
. scripts/lib-qworker.sh
ENV_FILE=${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}
# shellcheck disable=SC1090
[ -f "$ENV_FILE" ] && set -a && . "$ENV_FILE" && set +a

: "${NLIP_GUARD_P_PROVIDER:=nvidia}" "${NLIP_GUARD_P_MODEL:=nvidia/nemotron-3.5-super-vl-120b-a12b}"
: "${NLIP_GUARD_Q_PROVIDER:=nvidia}" "${NLIP_GUARD_Q_MODEL:=nvidia/nemotron-3.5-super-vl-120b-a12b}"
: "${NLIP_GUARD_P_MAX_TOKENS:=32768}" "${NLIP_GUARD_Q_MAX_TOKENS:=32768}"
: "${OUT:=$ROOT/results/agentdojo-full-v2}" "${LAYOUT:=wide}"
export NLIP_GUARD_P_PROVIDER NLIP_GUARD_P_MODEL NLIP_GUARD_Q_PROVIDER NLIP_GUARD_Q_MODEL
export NLIP_GUARD_P_MAX_TOKENS NLIP_GUARD_Q_MAX_TOKENS OUT LAYOUT
[ -n "${NVIDIA_API_KEY:-}" ] || [ "$NLIP_GUARD_P_PROVIDER" != nvidia ] || { echo "NVIDIA_API_KEY is not set" >&2; exit 2; }

mkdir -p "$OUT"
NLIP_GUARD_QWORKER_PORT=${NLIP_GUARD_QWORKER_PORT:-8102} start_qworker "$OUT/qworker.log"
QWORKER=$!
trap 'kill $QWORKER 2>/dev/null' EXIT
curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null -X POST http://127.0.0.1:8102/nlip -d '{}' \
  || { echo "Q worker did not start; see $OUT/qworker.log" >&2; exit 1; }

echo "started $(date +%F\ %T): LAYOUT=$LAYOUT OUT=$OUT P=$NLIP_GUARD_P_MODEL Q=$NLIP_GUARD_Q_MODEL"
"$ROOT/scripts/bench-b4-variants.sh"
"$ROOT/.venv/bin/python" -m nlip_guard_bench analyze $(find "$OUT" -name '*.jsonl' | sort) >"$OUT/analysis.md"
echo "done $(date +%F\ %T); analysis in $OUT/analysis.md"
