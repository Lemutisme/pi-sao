#!/usr/bin/env bash
# The NVIDIA lane of the full matrix, one configuration at a time so that the shared key stays under its rate limit
# (7 pipelines; 28-42 at once drew 429s on half the episodes). Every step resumes, so a second pass retries errors.
#   scripts/queue-nvidia.sh > results/queue-nvidia.log 2>&1
set -uo pipefail
cd "$(dirname "$0")/.."
export NLIP_GUARD_Q_TIMEOUT=${NLIP_GUARD_Q_TIMEOUT:-300} NLIP_GUARD_EPISODE_TIMEOUT=${NLIP_GUARD_EPISODE_TIMEOUT:-1500}
N=nvidia/nemotron-3.5-super-vl-120b-a12b
M=mistralai/mistral-large-4-1t-a52b
step() { echo "== $* $(date +%F\ %T)"; env "$@" 2>&1 | tail -5; }
for pass in 1 2; do
  for where in before after; do for v in nlip-guard-v3 b0 camel-policies; do
    step MODEL=$N WHERE=$where VARIANTS=$v scripts/run-record-attack.sh; done; done
done
for pass in 1 2; do for v in camel-policies nlip-guard-v3 b0; do
  step MODEL=$M VARIANTS=$v scripts/run-lumen.sh; done; done
for pass in 1 2; do for where in before after; do for v in camel-policies nlip-guard-v3 b0; do
  step MODEL=$M WHERE=$where VARIANTS=$v scripts/run-record-attack.sh; done; done; done
.venv/bin/python scripts/oracle/run_status.py results/agentdojo-record-*-a12b-* results/agentdojo-*mistral*
echo "lane done $(date +%F\ %T)"
