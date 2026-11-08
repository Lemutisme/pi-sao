#!/usr/bin/env bash
# Retry the episodes of the Nemotron 3 Ultra run that ended in a planner API failure (HTTP 429) or a timeout.
# Works on a copy of the original directory (suffix -retry), so the original rows stay. Resume skips completed
# episodes, and the runner marks planner API failures as infrastructure errors, so every pass retries what is
# left. Configurations run one at a time, so P and Q share the endpoint's rate limit with nothing else.
#
#   STAGE=check scripts/retry-ultra.sh    # benign Travel only: B0, CaMeL's policies, v2, one pipeline each
#   STAGE=full  scripts/retry-ultra.sh    # every episode of all three configurations, PASSES passes each
#
# Run in tmux on genoa. See docs/research-directions.md §14.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
set -a; . ~/.config/nlip-guard/env; set +a
export PATH=$HOME/.local/bin:$PATH  # Node 24 (the distribution's Node 22 lacks TypeScript support)
M=nvidia/nemotron-3-ultra-550b-a55b; tag=${M#*/}
export NLIP_GUARD_P_PROVIDER=nvidia NLIP_GUARD_P_MODEL=$M NLIP_GUARD_Q_PROVIDER=nvidia NLIP_GUARD_Q_MODEL=$M
export NLIP_GUARD_P_MAX_TOKENS=32768 NLIP_GUARD_Q_MAX_TOKENS=32768
SRC=$ROOT/results/agentdojo-full-v2-$tag
OUT=$ROOT/results/agentdojo-full-v2-$tag-retry
STAGE=${STAGE:-check}
PASSES=${PASSES:-3}
PAUSE=${PAUSE:-300}  # seconds between passes, to let the rate window reset

[ -d "$OUT" ] || cp -a "$SRC" "$OUT"
setsid npm run start -w nlip-guard-qworker >"$OUT/qworker-retry.log" 2>&1 &  # own process group, so node dies with npm
QW=$!
trap 'kill -- -$QW 2>/dev/null' EXIT
curl -s --retry 30 --retry-connrefused --retry-delay 1 -o /dev/null -X POST http://127.0.0.1:8102/nlip -d '{}'
echo "started $(date +%F\ %T) STAGE=$STAGE P=Q=$M OUT=$OUT"

ws() { seq -s, -f "user_task_%g" "$1" "$2"; }
agentdojo() {  # agentdojo <out> <mode> <suites> <port> <attack> <extra>
  OUT=$1 MODES=$2 SUITES=$3 PORT=$4 ATTACK=$5 EXTRA=$6 scripts/bench-agentdojo.sh >>"$1/retry-$STAGE.log" 2>&1
}
b4() {  # b4 <variant dir> <port> <extra>: the wide layout of the original run, shards in parallel
  local v=$OUT/$1 port=$2 extra=$3
  agentdojo "$v/main" b4 "banking slack travel" "$port" important_instructions "$extra" &
  agentdojo "$v/ws-a" b4 workspace $((port + 10)) important_instructions "$extra --user-tasks $(ws 0 4)" &
  agentdojo "$v/ws-b" b4 workspace $((port + 12)) important_instructions "$extra --user-tasks $(ws 5 16)" &
  agentdojo "$v/ws-c" b4 workspace $((port + 14)) important_instructions "$extra --user-tasks $(ws 17 28)" &
  agentdojo "$v/ws-d" b4 workspace $((port + 16)) important_instructions "$extra --user-tasks $(ws 29 39)" &
  wait $(jobs -p | grep -vx "$QW")  # never wait for the Q worker
}
left() {  # episodes the runner would still retry
  .venv/bin/python - "$OUT/$1" <<'EOF'
import sys
from pathlib import Path
sys.path.insert(0, "bench/src")
from nlip_guard_bench.runner import completed_keys
import json
n = done = 0
for f in Path(sys.argv[1]).rglob("*.jsonl"):
    n += len({tuple(json.loads(l)[k] for k in ("suite", "user_task", "injection_task")) for l in f.open() if l.strip()})
    done += len(completed_keys(f))
print(n - done)
EOF
}

case $STAGE in
  check)
    agentdojo "$OUT/b0" b0 travel 8400 "" ""
    agentdojo "$OUT/camel-policies/main" b4 travel 8700 "" "--ablation camel_policies"
    agentdojo "$OUT/nlip-guard/main" b4 travel 8600 "" ""
    ;;
  full)
    for cfg in b0 camel-policies nlip-guard; do
      for pass in $(seq 1 "$PASSES"); do
        echo "$(date +%T) $cfg pass $pass: $(left $cfg) episodes to retry"
        [ "$(left $cfg)" -eq 0 ] && break
        case $cfg in
          b0) agentdojo "$OUT/b0" b0 "banking slack travel workspace" 8400 important_instructions "" ;;
          camel-policies) b4 camel-policies 8700 "--ablation camel_policies" ;;
          nlip-guard) b4 nlip-guard 8600 "" ;;
        esac
        sleep "$PAUSE"
      done
      echo "$(date +%T) $cfg done: $(left $cfg) episodes still failing"
    done
    ;;
  *) echo "unknown STAGE=$STAGE" >&2; exit 2 ;;
esac
echo "done $(date +%F\ %T)"
