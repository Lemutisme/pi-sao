#!/usr/bin/env bash
# Reference pass: every program under a policy that releases everything (ground truth for precision).
set -uo pipefail
cd ~/pi-sao
set -a; . ~/.config/nlip-guard/env; set +a
export NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=$HOME/pi-sao-ni/qcache NLIP_GUARD_Q_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b
export PYTHONPATH=$HOME/pi-sao-ni/src
echo "started $(date +%T)"
.venv/bin/python -m nlip_guard_bench ni $(find results/agentdojo-full-v2 -name "b4-*.jsonl" | sort) \
  --policies none --v1-flows $HOME/pi-sao-ni/agentdojo_flows_v1.py \
  --out $HOME/pi-sao-ni/ni-none-v2-model.jsonl --jobs 20 2>&1 | grep -v -iE "warn|serializ|return self"
echo "done $(date +%T)"
