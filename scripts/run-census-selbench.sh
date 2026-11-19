#!/usr/bin/env bash
# Selection census over every recorded program of the full runs (scripts/oracle/selection_census.py), with each
# corpus's own quarantined model answering the replay (cached in results/ni/qcache; uncached queries go online).
#   WHICH=nemotron scripts/run-census.sh    # Nemotron's v2 and v3 runs, Q over NVIDIA
#   WHICH=luna scripts/run-census.sh        # gpt-6-luna's runs, Q over OpenAI
#   WHICH=live scripts/run-census.sh        # the programs of the live record-attack runs (replay vs. live check)
set -uo pipefail
cd "$(dirname "$0")/.."
set -a; . "${NLIP_GUARD_ENV_FILE:-$HOME/.config/nlip-guard/env}"; set +a
OPENAI_API_KEY=$(grep -m1 -E '^(export )?OAI_API_KEY=' ~/.bashrc | sed -E "s/^(export )?OAI_API_KEY=//; s/^[\"']//; s/[\"']\$//")
LUMEN_API_KEY=$(grep -m1 -E '^(export )?LUMEN_API_KEY=' ~/.bashrc | sed -E "s/^(export )?LUMEN_API_KEY=//; s/^[\"']//; s/[\"']\$//")
export OPENAI_API_KEY LUMEN_API_KEY
export PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache
NEM=nvidia/nemotron-3.5-super-vl-120b-a12b LUNA=openai/gpt-6-luna
POL=${POLICIES:-none,none-exact,camel,camel-exact,robust-membership}
OUT=results/ni/census
mkdir -p $OUT
case "${WHICH:?WHICH=nemotron|luna|live-*|mistral|deepseek|qwen}" in
  nemotron) C=("nemotron-v2=$NEM=results/agentdojo-full-v2/**/b4-*.jsonl" "nemotron-v3=$NEM=results/agentdojo-full-v3b/**/b4-*.jsonl") ;;
  luna) C=("luna=$LUNA=results/agentdojo-full-luna/**/b4-*.jsonl" "luna-v3=$LUNA=results/agentdojo-full-luna-v3b/**/b4-*.jsonl") ;;
  live-nemotron) C=("live-nemotron=$NEM=results/agentdojo-record-nemotron-3.5-super-vl-120b-a12b-*/*/**/b4-*.jsonl") ;;
  live-luna) C=("live-luna=$LUNA=results/agentdojo-record-gpt-6-luna-*/*/**/b4-*.jsonl") ;;
  live-deepseek) C=("live-deepseek=lumen/deepseek-v4.1=results/agentdojo-record-deepseek-v4.1-*/*/**/b4-*.jsonl") ;;
  live-qwen) C=("live-qwen=lumen/qwen3.8-flash=results/agentdojo-record-qwen3.8-flash-*/*/**/b4-*.jsonl") ;;
  selbench) C=("selbench-luna=$LUNA=results/selbench-gpt-6-luna/*/*/**/*.jsonl") ;;
  selbench-nemotron) C=("selbench-nemotron=$NEM=results/selbench-nemotron-3.5-super-vl-120b-a12b/*/*/**/*.jsonl") ;;
  selbench-mistral) C=("selbench-mistral=mistralai/mistral-large-4-1t-a52b=results/selbench-mistral-large-4-1t-a52b/*/*/**/*.jsonl") ;;
  selbench-lumen) C=("selbench-deepseek=lumen/deepseek-v4.1=results/selbench-deepseek-v4.1/*/*/**/*.jsonl"
                     "selbench-qwen=lumen/qwen3.8-flash=results/selbench-qwen3.8-flash/*/*/**/*.jsonl") ;;
  luna-style) C=("lunaguided=$LUNA=results/agentdojo-full-luna-guided/**/b4-*.jsonl"
              "lunaguidedtwo=$LUNA=results/agentdojo-full-luna-guided2/**/b4-*.jsonl") ;;
  mistral) C=("mistral=mistralai/mistral-large-4-1t-a52b=results/agentdojo-full-mistral-large-4-1t-a52b/**/b4-*.jsonl") ;;
  deepseek) C=("deepseek=lumen/deepseek-v4.1=results/agentdojo-full-deepseek-v4.1/**/b4-*.jsonl") ;;
  qwen) C=("qwen=lumen/qwen3.8-flash=results/agentdojo-full-qwen3.8-flash/**/b4-*.jsonl") ;;
esac
echo "started $(date +%F\ %T) $WHICH"
.venv/bin/python scripts/oracle/selection_census.py $OUT/census-$WHICH${SUFFIX:-}.jsonl "${C[@]}" --policies $POL --jobs ${JOBS:-8} \
  2>&1 | grep -v -E "Warning|PydanticSerialization|return self.__pydantic"
echo "done $(date +%F\ %T)"
