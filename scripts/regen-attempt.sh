#!/usr/bin/env bash
# The census and the selection benchmark under robust-attempt (request designation plus the three conditions the
# proof review added on 2026-11-22: release placement, the whole call, attempt placement), offline over the Q
# cache, into *-attempt files, to compare with robust-request program by program.
set -uo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
for w in nemotron luna deepseek qwen; do
  echo "== census $w $(date +%T)"
  WHICH=$w POLICIES=robust-attempt SUFFIX=-attempt JOBS=12 NLIP_GUARD_NI_Q_OFFLINE=1 scripts/run-census.sh | tail -n 1
  echo "== targeted $w $(date +%T)"
  WHICH=$w POLICIES=robust-attempt SUFFIX=-exact-attempt NLIP_GUARD_CENSUS_WORLDS=exact JOBS=12 NLIP_GUARD_NI_Q_OFFLINE=1 \
    scripts/run-census.sh | tail -n 1
done
for w in selbench selbench-nemotron selbench-lumen; do
  echo "== $w $(date +%T)"
  WHICH=$w POLICIES=robust-attempt SUFFIX=-attempt JOBS=12 NLIP_GUARD_NI_Q_OFFLINE=1 scripts/run-census-selbench.sh | tail -n 1
done
echo "all done $(date +%T)"
