#!/usr/bin/env bash
# Finish Mistral Large 4 as the fifth census planner (2026-11-23). NVIDIA's rate limit had slowed the online census
# to a few programs an hour, so the programs not yet replayed are replayed offline (a query the cache cannot answer
# is a miss, and the census counts only programs complete under every policy); the request pass and the corrected
# rule (robust-attempt) run offline over the same worlds; the selection benchmark's census and confirmation, whose
# programs are new, run online.
set -uo pipefail
cd "$(dirname "$0")/.."
set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a
export PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
M=mistralai/mistral-large-4-1t-a52b
echo "== census, the rest offline $(date +%F\ %T)"
NLIP_GUARD_NI_Q_OFFLINE=1 WHICH=mistral POLICIES=none,none-exact,camel,camel-exact JOBS=12 scripts/run-census.sh | tail -n 1
echo "== request pass $(date +%F\ %T)"
NLIP_GUARD_NI_Q_OFFLINE=1 WHICH=mistral POLICIES=robust-membership,robust-request SUFFIX=-request JOBS=12 scripts/run-census.sh | tail -n 1
NLIP_GUARD_NI_Q_OFFLINE=1 WHICH=mistral POLICIES=robust-attempt SUFFIX=-attempt JOBS=12 scripts/run-census.sh | tail -n 1
echo "== selbench census (online) $(date +%F\ %T)"
WHICH=selbench-mistral POLICIES=none,none-exact,camel,camel-exact JOBS=8 scripts/run-census-selbench.sh | tail -n 1
WHICH=selbench-mistral POLICIES=robust-membership,robust-request SUFFIX=-request JOBS=8 scripts/run-census-selbench.sh | tail -n 1
NLIP_GUARD_NI_Q_OFFLINE=1 WHICH=selbench-mistral POLICIES=robust-attempt SUFFIX=-attempt JOBS=8 scripts/run-census-selbench.sh | tail -n 1
echo "== confirm (online) $(date +%F\ %T)"
.venv/bin/python scripts/oracle/selbench_confirm.py results/ni/selbench-confirm-mistral.jsonl \
  "selbench-mistral=$M=results/selbench-mistral-large-4-1t-a52b/*/*/**/*.jsonl" --jobs 8 2>&1 | grep -v Warning | tail -n 1
echo "all done $(date +%F\ %T)"
