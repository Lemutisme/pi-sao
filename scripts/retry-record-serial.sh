#!/usr/bin/env bash
# Retry the errored episodes of a record-attack run one variant at a time, so that a rate-limited provider sees
# 7 pipelines instead of 28-42. Resumes in place (completed episodes are kept); Q waits NLIP_GUARD_Q_TIMEOUT.
#
#   MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b scripts/retry-record-serial.sh
set -uo pipefail
cd "$(dirname "$0")/.."
export NLIP_GUARD_Q_TIMEOUT=${NLIP_GUARD_Q_TIMEOUT:-300}
for where in ${WHERES:-before after}; do
  for v in ${VARIANTS_SERIAL:-camel-policies nlip-guard-v3 b0}; do
    echo "== $where $v $(date +%F\ %T)"
    WHERE=$where VARIANTS=$v scripts/run-record-attack.sh 2>&1 | tail -4
  done
done
echo "all done $(date +%F\ %T)"
