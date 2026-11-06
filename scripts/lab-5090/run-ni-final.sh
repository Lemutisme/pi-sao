#!/usr/bin/env bash
# Noninterference oracle over the v2 programs, with the cached real quarantined model.
set -uo pipefail
cd ~/pi-sao
set -a; . ~/.config/nlip-guard/env; set +a
export NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=$HOME/pi-sao-ni/qcache NLIP_GUARD_Q_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b
export PYTHONPATH=$HOME/pi-sao-ni/src
echo "started $(date +%T)"
.venv/bin/python -m nlip_guard_bench ni $(find results/agentdojo-full-v2 -name "b4-*.jsonl" | sort) \
  --policies none,camel,nlip-guard-v1,nlip-guard,sticky,robust --v1-flows $HOME/pi-sao-ni/agentdojo_flows_v1.py \
  --out $HOME/pi-sao-ni/ni-v2-final.jsonl --jobs 16 2>&1 | grep -v -iE "warn|serializ|return self"
echo "done $(date +%T)"
