#!/usr/bin/env bash
# Refill Mistral's census (2026-11-23): the programs that queue-mistral-finish.sh replayed offline, and any other row
# with a miss, are dropped and replayed online; then the request and corrected-rule passes for them, offline.
set -uo pipefail
cd "$(dirname "$0")/.."
set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a
export PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
drop_misses() {
  .venv/bin/python - "$1" <<'PY'
import json, sys
p = sys.argv[1]
rows = [json.loads(l) for l in open(p) if l.strip()]
keep = [r for r in rows if not any(x.get("miss") for res in r["policies"].values() for x in res.values())]
open(p, "w").writelines(json.dumps(r) + "\n" for r in keep)
print(f"{p}: dropped {len(rows) - len(keep)} rows with a miss, kept {len(keep)}")
PY
}
for s in "" -request -attempt; do drop_misses results/ni/census/census-mistral$s.jsonl; done
echo "== census online $(date +%F\ %T)"
NLIP_GUARD_CENSUS_SHUFFLE=1 WHICH=mistral POLICIES=none,none-exact,camel,camel-exact JOBS=8 scripts/run-census.sh | tail -n 1
echo "== request and corrected-rule passes offline $(date +%F\ %T)"
NLIP_GUARD_NI_Q_OFFLINE=1 WHICH=mistral POLICIES=robust-membership,robust-request SUFFIX=-request JOBS=12 scripts/run-census.sh | tail -n 1
NLIP_GUARD_NI_Q_OFFLINE=1 WHICH=mistral POLICIES=robust-attempt SUFFIX=-attempt JOBS=12 scripts/run-census.sh | tail -n 1
echo "all done $(date +%F\ %T)"
