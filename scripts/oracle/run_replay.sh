#!/usr/bin/env bash
# Replay every program of the v2 run under the given policies (bench/src/nlip_guard_bench/noninterference.py)
# over a frozen cache of quarantined-model answers: a cached input gets the model's answer, any other input the
# deterministic extractor's, so the quarantined model is a fixed function of its input in every run. Each row
# records how many answers came from the extractor (q_fallbacks). No network access.
#   FOUR_RUN=1 scripts/oracle/run_replay.sh OUT_JSONL POLICIES [JOBS]
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONPATH=gateway/src:bench/src NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
export NLIP_GUARD_NI_Q_OFFLINE=fallback NLIP_GUARD_NI_FOUR_RUN=${FOUR_RUN:-0}
echo "started $(date +%H:%M:%S) four-run=$NLIP_GUARD_NI_FOUR_RUN"
.venv/bin/python -m nlip_guard_bench ni $(find results/agentdojo-full-v2 -name 'b4-*.jsonl' | sort) \
    --policies "$2" --v1-flows scripts/oracle/agentdojo_flows_v1.py --out "$1" --jobs "${3:-32}"
echo "done $(date +%H:%M:%S)"
