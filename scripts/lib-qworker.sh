# Sourced by the run scripts. start_qworker LOG starts the quarantined-model worker on $NLIP_GUARD_QWORKER_PORT in
# the background, so that `QW=$!` right after it is the worker's own PID (node, not npm: killing npm left node
# running, and orphaned workers kept their ports for hours). It refuses a port that is already in use: an orphan
# from an earlier run answers with that run's model and key, and a run that reused one silently queried the wrong
# model (2026-11-15: a gpt-6-luna run used a stale deepseek-v4.1 worker).
start_qworker() {
  local log=$1 port=${NLIP_GUARD_QWORKER_PORT:?NLIP_GUARD_QWORKER_PORT is not set}
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
    echo "port $port is already in use (an orphaned Q worker?); stop it before starting this run" >&2
    exit 1
  fi
  (cd "$(dirname "${BASH_SOURCE[0]}")/../packages/nlip-guard-qworker" && exec node --experimental-strip-types src/qworker.ts) \
    >"$log" 2>&1 &
}
