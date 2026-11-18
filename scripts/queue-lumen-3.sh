#!/usr/bin/env bash
# Lumen, third lane: the live census of DeepSeek's and Qwen's record-attack programs (replay against live), then the
# full runs' remaining episodes. Stops when Lumen reports a spent budget.
#   scripts/queue-lumen-3.sh > results/queue-lumen-3.log 2>&1
set -uo pipefail
cd "$(dirname "$0")/.."
spent() { find "$1" -name '*.jsonl' -mmin -90 -exec tail -n 20 {} + 2>/dev/null | grep -c -E "insufficient_quota|Coin budget exhausted" || true; }
for m in deepseek qwen; do
  echo "== live census $m $(date +%F\ %T)"; WHICH=live-$m POLICIES=camel,robust-membership JOBS=8 scripts/run-census.sh 2>&1 | tail -n 2
done
export NLIP_GUARD_Q_TIMEOUT=300 NLIP_GUARD_EPISODE_TIMEOUT=1500 QPORT=8212 PORTBASE=9800
for pass in 1 2; do for m in deepseek-v4.1 qwen3.8-flash; do for v in camel-policies nlip-guard-v3 b0; do
  echo "== $m $v $(date +%F\ %T)"; MODEL=$m VARIANTS=$v scripts/run-lumen.sh 2>&1 | tail -n 5
  if [ "$(spent results/agentdojo-full-$m)" -gt 5 ]; then echo "Lumen budget exhausted; lane stopped $(date +%F\ %T)"; exit 2; fi
done; done; done
echo "lane done $(date +%F\ %T)"
