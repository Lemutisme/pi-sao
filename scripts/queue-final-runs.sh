#!/usr/bin/env bash
# Full AgentDojo runs of the final rule (request designation and the three conditions of the second proof pass:
# NLIP_GUARD_REQUEST_DESIGNATION=1) for the three planners that only have v3 runs. Two lanes in parallel:
#   NVIDIA: Mistral Large 4;
#   academic endpoint: DeepSeek V4.1, then Qwen3.8 Flash, waiting for the budget (one 1-token probe every 30
#   minutes) and resuming when an attempt ends with the budget spent.
#   nohup setsid scripts/queue-final-runs.sh > results/queue-final-runs.log 2>&1 &
set -uo pipefail
cd "$(dirname "$0")/.."
export NLIP_GUARD_REQUEST_DESIGNATION=1 NLIP_GUARD_Q_TIMEOUT=300 NLIP_GUARD_EPISODE_TIMEOUT=1500
KEY=$(grep -m1 -E '^(export )?LUMEN_API_KEY=' ~/.bashrc | sed -E "s/^(export )?LUMEN_API_KEY=//; s/^[\"']//; s/[\"']\$//")
URL=${NLIP_GUARD_LUMEN_URL:-https://lumen.ncsa.illinois.edu/v1}
available() {
  curl -s -m 120 "$URL/chat/completions" -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
    -d '{"model":"qwen3.8-flash","max_tokens":1,"messages":[{"role":"user","content":"ok"}]}' | grep -q '"choices"'
}
spent_since() {  # rows of a run started since $2 that report a spent budget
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
(
  echo "== nvidia: mistral $(date +%F\ %T)"
  for attempt in 1 2; do  # the second attempt retries what timed out
    MODEL=mistralai/mistral-large-4-1t-a52b VARIANTS=nlip-guard-v3 QPORT=8252 PORTBASE=9600 \
      OUTDIR=$PWD/results/agentdojo-full-mistral-large-4-1t-a52b-final scripts/run-lumen.sh 2>&1 | tail -n 1
  done
  echo "== nvidia lane done $(date +%F\ %T)"
) &
(
  for m in deepseek-v4.1 qwen3.8-flash; do
    echo "== lumen: $m $(date +%F\ %T)"
    while true; do
      until available; do echo "   budget spent $(date +%F\ %T)"; sleep 1800; done
      START=$(date +%Y-%m-%dT%H:%M:%S)
      MODEL=$m VARIANTS=nlip-guard-v3 QPORT=8262 PORTBASE=9650 OUTDIR=$PWD/results/agentdojo-full-$m-final \
        scripts/run-lumen.sh 2>&1 | tail -n 1
      s=$(spent_since results/agentdojo-full-$m-final "$START"); echo "   quota errors in this attempt: $s"
      [ "$s" -gt 5 ] || break
    done
  done
  echo "== lumen lane done $(date +%F\ %T)"
) &
wait
echo "all done $(date +%F\ %T)"
