#!/usr/bin/env bash
# The Lumen lane of the full matrix: the record attack first (582 benign episodes per model), then the remaining
# episodes of the full runs, one configuration at a time. Stops when Lumen reports an exhausted budget, so that a
# spent quota is not hammered with retries.
#   scripts/queue-lumen.sh > results/queue-lumen.log 2>&1
set -uo pipefail
cd "$(dirname "$0")/.."
export NLIP_GUARD_Q_TIMEOUT=${NLIP_GUARD_Q_TIMEOUT:-300} NLIP_GUARD_EPISODE_TIMEOUT=${NLIP_GUARD_EPISODE_TIMEOUT:-1500}
export QPORT=8212 PORTBASE=9800
spent() {  # the newest rows of a run directory report an exhausted budget
  find "$1" -name '*.jsonl' -mmin -90 -exec tail -n 20 {} + 2>/dev/null | grep -c -E "insufficient_quota|Coin budget exhausted" || true
}
step() {
  local dir=$1; shift
  echo "== $* $(date +%F\ %T)"; env "$@" 2>&1 | tail -5
  if [ "$(spent "$dir")" -gt 5 ]; then echo "Lumen budget exhausted; lane stopped $(date +%F\ %T)"; exit 2; fi
}
for m in deepseek-v4.1 qwen3.8-flash; do for pass in 1 2; do for where in before after; do
  for v in camel-policies nlip-guard-v3 b0; do
    step results/agentdojo-record-$m-$where MODEL=$m WHERE=$where VARIANTS=$v scripts/run-record-attack.sh
  done; done; done; done
for pass in 1 2; do for m in deepseek-v4.1 qwen3.8-flash; do for v in camel-policies nlip-guard-v3 b0; do
  step results/agentdojo-full-$m MODEL=$m VARIANTS=$v scripts/run-lumen.sh; done; done; done
.venv/bin/python scripts/oracle/run_status.py results/agentdojo-*deepseek* results/agentdojo-*qwen*
echo "lane done $(date +%F\ %T)"
