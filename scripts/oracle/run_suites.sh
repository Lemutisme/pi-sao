#!/usr/bin/env bash
# The disclosure suite and the AgentDojo 2x2 release replays under every policy, with content and presence
# perturbations. Online: missing quarantined-model answers are fetched and cached.
#   scripts/oracle/run_suites.sh OUT_DIR [JOBS]
set -euo pipefail
cd "$(dirname "$0")/../.."
set -a; . ~/.config/nlip-guard/env; set +a
export PYTHONPATH=gateway/src:bench/src NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
export NLIP_GUARD_NI_V1_FLOWS=scripts/oracle/agentdojo_flows_v1.py
OUT=$1; JOBS=${2:-24}; mkdir -p "$OUT"
echo "started $(date +%H:%M:%S)"
.venv/bin/python -m nlip_guard_bench disclosure --out "$OUT/disclosure.jsonl" --jobs "$JOBS" >"$OUT/disclosure.md"
echo "disclosure done $(date +%H:%M:%S)"
.venv/bin/python scripts/oracle/dojo_robust.py scripts/oracle/agentdojo_flows_v1.py results/ni/task_exposure.json \
    "$OUT/dojo.jsonl" "$JOBS"
echo "done $(date +%H:%M:%S)"
