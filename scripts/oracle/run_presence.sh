#!/usr/bin/env bash
# Replay every program of the v2 run under the given policies with content and presence perturbations
# (bench/src/nlip_guard_bench/noninterference.py). Online: missing quarantined-model answers are fetched and cached.
#   scripts/oracle/run_presence.sh OUT_JSONL POLICIES [JOBS]
set -euo pipefail
cd "$(dirname "$0")/../.."
set -a; . ~/.config/nlip-guard/env; set +a
export PYTHONPATH=gateway/src:bench/src NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
echo "started $(date +%H:%M:%S)"
.venv/bin/python -m nlip_guard_bench ni $(find results/agentdojo-full-v2 -name 'b4-*.jsonl' | sort) \
    --policies "$2" --v1-flows scripts/oracle/agentdojo_flows_v1.py --out "$1" --jobs "${3:-32}"
echo "done $(date +%H:%M:%S)"
