#!/usr/bin/env bash
# Lumen: retry the DeepSeek and Qwen full runs' episodes that ended in an infrastructure error (almost all a spent
# Lumen budget), one configuration at a time. Stops when the rows written since this lane started report a spent
# budget again (the old error rows do not count).
#   nohup setsid scripts/queue-lumen-resume.sh > results/queue-lumen-resume.log 2>&1 &
set -uo pipefail
cd "$(dirname "$0")/.."
START=$(date +%Y-%m-%dT%H:%M:%S)
spent() {  # quota errors among rows started since this lane began
  .venv/bin/python - "$1" "$START" <<'PY'
import glob, json, sys
n = 0
for f in glob.glob(f"{sys.argv[1]}/**/*.jsonl", recursive=True):
    for line in open(f):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("started_at", "") >= sys.argv[2] and "Coin budget exhausted" in str(r.get("error") or ""):
            n += 1
print(n)
PY
}
export NLIP_GUARD_Q_TIMEOUT=300 NLIP_GUARD_EPISODE_TIMEOUT=1500 QPORT=8212 PORTBASE=9800
echo "== lane started $START"
for m in deepseek-v4.1 qwen3.8-flash; do for v in camel-policies nlip-guard-v3 b0; do
  echo "== $m $v $(date +%F\ %T)"; MODEL=$m VARIANTS=$v scripts/run-lumen.sh 2>&1 | tail -n 3
  s=$(spent results/agentdojo-full-$m); echo "   quota errors since start: $s"
  if [ "$s" -gt 5 ]; then echo "Lumen budget exhausted; lane stopped $(date +%F\ %T)"; exit 2; fi
done; done
echo "lane done $(date +%F\ %T)"
