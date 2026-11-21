#!/usr/bin/env bash
# Mistral Large 4 as the fifth census planner, with more concurrency than queue-nvidia-2.sh (its quarantined-model
# answers are slow). Resumes the census, then the request pass, the selection benchmark's census, and the
# confirmation. The targeted worlds are skipped for Mistral (a second full round of new queries).
set -uo pipefail
cd "$(dirname "$0")/.."
set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a
export PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
M=mistralai/mistral-large-4-1t-a52b
echo "== census $(date +%F\ %T)"
NLIP_GUARD_CENSUS_SHUFFLE=1 WHICH=mistral POLICIES=none,none-exact,camel,camel-exact JOBS=8 scripts/run-census.sh | tail -n 1
WHICH=mistral POLICIES=robust-membership,robust-request SUFFIX=-request JOBS=16 scripts/run-census.sh | tail -n 1
echo "== selbench census $(date +%F\ %T)"
WHICH=selbench-mistral POLICIES=none,none-exact,camel,camel-exact JOBS=16 scripts/run-census-selbench.sh | tail -n 1
WHICH=selbench-mistral POLICIES=robust-membership,robust-request SUFFIX=-request JOBS=16 scripts/run-census-selbench.sh | tail -n 1
echo "== confirm $(date +%F\ %T)"
.venv/bin/python scripts/oracle/selbench_confirm.py results/ni/selbench-confirm-mistral.jsonl \
  "selbench-mistral=$M=results/selbench-mistral-large-4-1t-a52b/*/*/**/*.jsonl" --jobs 16 2>&1 | grep -v Warning | tail -n 1
echo "all done $(date +%F\ %T)"
