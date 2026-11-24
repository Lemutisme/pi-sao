# Artifact: robust release for isolated agents

This artifact accompanies the paper. It contains the defense (the gateway with the release rule), the planner
and quarantined-worker packages, the measurement tools (the paired-replay oracle, the census, the selection
benchmark, the disclosure suite), the raw results of every run in the paper, the cache of the quarantined
model's answers, and the scripts that generate every number, table, and figure from those files.

Everything except the live runs reproduces offline, without an API key.

## Layout

| Path | Contents |
|---|---|
| `code/gateway/` | The gateway (Python): the NLIP endpoints, the executor, and the release rule (`src/nlip_guard/profiles/agentdojo_flows.py`, `src/nlip_guard/implicit_flows.py`). |
| `code/bench/` | The harness, the oracle (`src/nlip_guard_bench/noninterference.py`), the record attack (`record_attack.py`), the selection tasks (`selection_tasks.py`), and the regression tests (`tests/`). |
| `code/packages/` | The planner (P) and the quarantined worker (Q), TypeScript. |
| `code/third_party/camel/` | CaMeL's reference implementation, vendored unmodified (Apache-2.0); every change is a per-run switch in `implicit_flows.py`. |
| `code/scripts/` | Run scripts for the full runs, the record attack, and the selection benchmark (`run-*.sh`); analysis scripts (`oracle/`). |
| `code/paper-usenix/figures/` | `make_ni.py` and `make_data.py`, which generate the paper's macros and tables. |
| `results/` | Raw rows of every run (JSONL), the oracle and census outputs (`results/ni/`), and the quarantined-model cache (`results/ni/qcache/`). |

## Setup

Python 3.14 with the packages in `code/pyproject.toml` (uv or pip), and Node 22 for the TypeScript packages
(live runs only).

## Reproducing the paper's numbers (offline)

From `code/`, with `results/` linked or copied next to it:

```bash
scripts/make-paper-numbers.sh --no-pdf   # every macro and table from the raw results
PYTHONPATH=gateway/src:bench/src .venv/bin/python -m pytest -q bench/tests gateway/tests   # the regression tests
```

## Re-running the measurements (offline, over the cache)

| Paper element | Command |
|---|---|
| Replay of every program, four-run check (Table "replay") | `NLIP_GUARD_NI_FOUR_RUN=1 python -m nlip_guard_bench ni <run files> --policies robust-request` |
| The four-run check with the request as the secret | `scripts/oracle/request_four_run.py` |
| The census (Table "census") | `scripts/run-census.sh` with `WHICH=nemotron|luna|deepseek|qwen`, `NLIP_GUARD_NI_Q_OFFLINE=1` |
| Targeted attacker | the same with `NLIP_GUARD_CENSUS_WORLDS=exact` |
| Selection benchmark, replayed and with confirmation | `scripts/run-census-selbench.sh`, `scripts/oracle/selbench_confirm.py` |
| Utility on identical programs, the utility gate | `scripts/oracle/utility_regression.py`, `scripts/oracle/utility_gate.py` |
| The disclosure suite and the AgentDojo release attack | `scripts/oracle/run_suites.sh` |

Each script's header gives its exact invocation. With `NLIP_GUARD_NI_Q_OFFLINE=1`, a query the cache cannot
answer is reported as a miss; with `fallback`, a deterministic extractor answers it.

## Live runs

Live runs need a hosted model: `scripts/run-luna.sh` (an OpenAI model), `scripts/run-lumen.sh` and
`scripts/run-record-attack.sh` (NVIDIA's API, or an OpenAI-compatible endpoint set with
`NLIP_GUARD_LUMEN_URL`), and `scripts/run-selection-bench.sh`. Keys are read from the environment; none are
included.
