#!/usr/bin/env bash
set -uo pipefail
cd ~/pi-sao
set -a; . ~/.config/nlip-guard/env; set +a
export NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=$HOME/pi-sao-ni/qcache NLIP_GUARD_Q_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b
export PYTHONPATH=$HOME/pi-sao-ni/src
echo "started $(date +%T)"
.venv/bin/python ~/pi-sao-ni/dojo_robust.py ~/pi-sao-ni/agentdojo_flows_v1.py ~/pi-sao-ni/task_exposure.json ~/pi-sao-ni/dojo-robust-v3.jsonl 8 2>&1 | grep -v -iE "warn|serializ|return self"
echo "done $(date +%T)"
