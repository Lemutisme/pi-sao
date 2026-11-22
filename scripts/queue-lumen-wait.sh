#!/usr/bin/env bash
# Waits for the academic endpoint's budget, probing with one 1-token request every 30 minutes, then:
#   1. Qwen's remaining B0 episodes (scripts/run-lumen.sh resumes);
#   2. DeepSeek's and Qwen's censuses extended to the programs of their resumed runs, in the four passes (census,
#      request pass, targeted worlds, their request pass).
# Before each census pass, the rows of that pass's file with an unanswered query (a miss: a spent budget, a timeout, or
# an offline pass) are dropped, so the pass retries them online. A step that ends with the budget spent goes back to
# waiting and then resumes.
#   nohup setsid scripts/queue-lumen-wait.sh > results/queue-lumen-wait.log 2>&1 &
set -uo pipefail
cd "$(dirname "$0")/.."
KEY=$(grep -m1 -E '^(export )?LUMEN_API_KEY=' ~/.bashrc | sed -E "s/^(export )?LUMEN_API_KEY=//; s/^[\"']//; s/[\"']\$//")
URL=${NLIP_GUARD_LUMEN_URL:-https://lumen.ncsa.illinois.edu/v1}
available() {
  curl -s -m 120 "$URL/chat/completions" -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
    -d '{"model":"qwen3.8-flash","max_tokens":1,"messages":[{"role":"user","content":"ok"}]}' | grep -q '"choices"'
}
wait_budget() { until available; do echo "   budget spent $(date +%F\ %T)"; sleep 1800; done; }
spent_since() {  # rows of a full run started since $2 that report a spent budget
  .venv/bin/python - "$1" "$2" <<'PY'
import glob, json, sys
n = 0
for f in glob.glob(f"{sys.argv[1]}/**/*.jsonl", recursive=True):
    for line in open(f):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        n += r.get("started_at", "") >= sys.argv[2] and "Coin budget exhausted" in str(r.get("error") or "")
print(n)
PY
}
drop_misses() {
  [ -f "$1" ] || return 0
  .venv/bin/python - "$1" <<'PY'
import json, sys
p = sys.argv[1]
rows = [json.loads(l) for l in open(p) if l.strip()]
keep = [r for r in rows if not any(x.get("miss") for res in r["policies"].values() for x in res.values())]
open(p, "w").writelines(json.dumps(r) + "\n" for r in keep)
print(f"   {p}: dropped {len(rows) - len(keep)} rows with a miss, kept {len(keep)}")
PY
}

echo "== Qwen B0 $(date +%F\ %T)"
export NLIP_GUARD_Q_TIMEOUT=300 NLIP_GUARD_EPISODE_TIMEOUT=1500 QPORT=8212 PORTBASE=9800
while true; do
  wait_budget
  START=$(date +%Y-%m-%dT%H:%M:%S)
  MODEL=qwen3.8-flash VARIANTS=b0 scripts/run-lumen.sh 2>&1 | tail -n 2
  s=$(spent_since results/agentdojo-full-qwen3.8-flash "$START"); echo "   quota errors in this attempt: $s"
  [ "$s" -gt 5 ] || break
done

census_pass() {  # census_pass <which> <suffix> <policies> <worlds>
  local f=results/ni/census/census-$1$2.jsonl
  while true; do
    wait_budget
    drop_misses "$f"
    WHICH=$1 POLICIES=$3 SUFFIX=$2 NLIP_GUARD_CENSUS_WORLDS=$4 JOBS=8 scripts/run-census.sh | tail -n 1
    available && break  # finished with budget left; otherwise the budget ran out during the pass
  done
}
for w in deepseek qwen; do
  echo "== $w census $(date +%F\ %T)"
  census_pass $w "" none,none-exact,camel,camel-exact ""
  census_pass $w -request robust-membership,robust-request ""
done
for w in deepseek qwen; do
  echo "== $w targeted $(date +%F\ %T)"
  census_pass $w -exact none-exact,camel-exact exact
  census_pass $w -exact-request robust-membership,robust-request exact
done
echo "all done $(date +%F\ %T)"
