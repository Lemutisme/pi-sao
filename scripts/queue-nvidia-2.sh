#!/usr/bin/env bash
# After the NVIDIA lane: Mistral Large 4 as the fifth planner. A last fill of its full runs, its selection
# benchmark, its census (all policies, the request pass, the targeted worlds), and the selection benchmark's
# census and confirmation. NVIDIA rate limits make every step slow; every step resumes.
set -uo pipefail
cd "$(dirname "$0")/.."
while ps -eo args | grep -q "[q]ueue-nvidia.sh"; do sleep 120; done
export NLIP_GUARD_Q_TIMEOUT=300 NLIP_GUARD_EPISODE_TIMEOUT=1500
M=mistralai/mistral-large-4-1t-a52b
for v in camel-policies nlip-guard-v3 b0; do
  echo "== fill $v $(date +%F\ %T)"; MODEL=$M VARIANTS=$v scripts/run-lumen.sh 2>&1 | tail -n 3
done
echo "== selection benchmark $(date +%F\ %T)"
MODEL=$M QPORT=8252 PORTBASE=10050 scripts/run-selection-bench.sh 2>&1 | tail -n 3
set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a
export PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
echo "== census $(date +%F\ %T)"
WHICH=mistral POLICIES=none,none-exact,camel,camel-exact JOBS=6 scripts/run-census.sh | tail -n 1
WHICH=mistral POLICIES=robust-membership,robust-request SUFFIX=-request JOBS=6 scripts/run-census.sh | tail -n 1
WHICH=mistral POLICIES=none-exact,camel-exact SUFFIX=-exact NLIP_GUARD_CENSUS_WORLDS=exact JOBS=6 scripts/run-census.sh | tail -n 1
WHICH=mistral POLICIES=robust-membership,robust-request SUFFIX=-exact-request NLIP_GUARD_CENSUS_WORLDS=exact JOBS=6 \
  scripts/run-census.sh | tail -n 1
echo "== selbench census and confirmation $(date +%F\ %T)"
WHICH=selbench-mistral POLICIES=none,none-exact,camel,camel-exact JOBS=6 scripts/run-census-selbench.sh | tail -n 1
WHICH=selbench-mistral POLICIES=robust-membership,robust-request SUFFIX=-request JOBS=6 scripts/run-census-selbench.sh | tail -n 1
.venv/bin/python scripts/oracle/selbench_confirm.py results/ni/selbench-confirm-mistral.jsonl \
  "selbench-mistral=$M=results/selbench-mistral-large-4-1t-a52b/*/*/**/*.jsonl" --jobs 6 2>&1 | grep -v Warning | tail -n 1
echo "all done $(date +%F\ %T)"
