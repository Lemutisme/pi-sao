#!/usr/bin/env bash
# After scripts/queue-lumen-resume.sh: extend DeepSeek's and Qwen's censuses to the programs their resumed full runs
# wrote (each census resumes, so only new programs are replayed), in the same four passes as before: the census, the
# request pass, the targeted worlds, and their request pass. Their own quarantined model answers over the academic
# endpoint (cached in results/ni/qcache).
#   nohup setsid scripts/queue-lumen-census.sh > results/queue-lumen-census.log 2>&1 &
set -uo pipefail
cd "$(dirname "$0")/.."
until grep -q -E "lane done|lane stopped" results/queue-lumen-resume.log 2>/dev/null; do sleep 120; done
echo "== resume lane finished; census $(date +%F\ %T)"
for w in deepseek qwen; do
  echo "== $w census $(date +%T)"
  WHICH=$w POLICIES=none,none-exact,camel,camel-exact JOBS=8 scripts/run-census.sh | tail -n 1
  echo "== $w request pass $(date +%T)"
  WHICH=$w POLICIES=robust-membership,robust-request SUFFIX=-request JOBS=8 scripts/run-census.sh | tail -n 1
  echo "== $w targeted $(date +%T)"
  WHICH=$w POLICIES=none-exact,camel-exact SUFFIX=-exact NLIP_GUARD_CENSUS_WORLDS=exact JOBS=8 scripts/run-census.sh | tail -n 1
  WHICH=$w POLICIES=robust-membership,robust-request SUFFIX=-exact-request NLIP_GUARD_CENSUS_WORLDS=exact JOBS=8 \
    scripts/run-census.sh | tail -n 1
done
echo "all done $(date +%F\ %T)"
