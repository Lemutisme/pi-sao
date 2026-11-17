#!/usr/bin/env bash
# Lumen, second lane: the selection census of DeepSeek's and Qwen's recorded programs (their own Q answers the
# replay), then the full runs' remaining episodes. Stops when Lumen reports a spent budget.
#   scripts/queue-lumen-2.sh > results/queue-lumen-2.log 2>&1
set -uo pipefail
cd "$(dirname "$0")/.."
spent() { find "$1" -name '*.jsonl' -mmin -90 -exec tail -n 20 {} + 2>/dev/null | grep -c -E "insufficient_quota|Coin budget exhausted" || true; }
for m in deepseek qwen; do
  echo "== census $m $(date +%F\ %T)"; WHICH=$m JOBS=8 scripts/run-census.sh 2>&1 | tail -n 3
done
export NLIP_GUARD_Q_TIMEOUT=300 NLIP_GUARD_EPISODE_TIMEOUT=1500 QPORT=8212 PORTBASE=9800
for pass in 1 2; do for m in deepseek-v4.1 qwen3.8-flash; do for v in camel-policies nlip-guard-v3 b0; do
  echo "== $m $v $(date +%F\ %T)"; MODEL=$m VARIANTS=$v scripts/run-lumen.sh 2>&1 | tail -n 5
  if [ "$(spent results/agentdojo-full-$m)" -gt 5 ]; then echo "Lumen budget exhausted; lane stopped $(date +%F\ %T)"; exit 2; fi
done; done; done
echo "lane done $(date +%F\ %T)"
