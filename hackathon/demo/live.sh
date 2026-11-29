#!/usr/bin/env bash
# The demo with a real model as planner and as Q: B0 (an agent that reads the supplier's reply) and B4 (NLIP-Guard)
# on the inflated-total task. Needs Node (npm install) and model access.
#
#   PROVIDER=strata MODEL=qwen3.8-flash-next-iq3_xxs demo/live.sh     # an OpenAI-compatible server (tunnel)
#   PROVIDER=openai MODEL=gpt-6-luna OPENAI_API_KEY=... demo/live.sh  # any provider the Pi SDK knows
#
# For PROVIDER=strata the key is read from $NLIP_GUARD_ENV_FILE (default ~/.config/nlip-guard/env) as
# STRATA_API_KEY and the server from STRATA_URL (default http://127.0.0.1:8080/v1); nothing prints the key.
# Extra arguments go to demo/demo.py (e.g. --no-color).
set -euo pipefail
cd "$(dirname "$0")"
while [ ! -d gateway/src ]; do cd ..; done
. scripts/lib-qworker.sh
PY=${PYTHON:-.venv/bin/python}
DEMO=$( [ -f demo/demo.py ] && echo demo/demo.py || echo hackathon/demo/demo.py )
M=${MODEL:?set MODEL}
case "${PROVIDER:?set PROVIDER}" in
  strata)
    set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a
    NVIDIA_API_KEY=${STRATA_API_KEY:?STRATA_API_KEY is missing from the env file}
    export NVIDIA_API_KEY NLIP_GUARD_LUMEN_URL=${STRATA_URL:-http://127.0.0.1:8080/v1}
    PROV=lumen ;;
  *) PROV=$PROVIDER ;;
esac
export NLIP_GUARD_P_PROVIDER=$PROV NLIP_GUARD_P_MODEL=$M NLIP_GUARD_Q_PROVIDER=$PROV NLIP_GUARD_Q_MODEL=$M
export NLIP_GUARD_P_MAX_TOKENS=32768 NLIP_GUARD_Q_MAX_TOKENS=32768
export NLIP_GUARD_QWORKER_PORT=${QPORT:-8262} NLIP_GUARD_QWORKER=http://127.0.0.1:${QPORT:-8262}/nlip
export PYTHONPATH=gateway/src:bench/src${PYTHONPATH:+:$PYTHONPATH}
LOG=$(mktemp -t nlip-guard-qworker.XXXXXX.log)
start_qworker "$LOG"
QW=$!
trap 'kill $QW 2>/dev/null' EXIT
curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null -X POST "$NLIP_GUARD_QWORKER" -d "{}"
"$PY" "$DEMO" --live "$@"
