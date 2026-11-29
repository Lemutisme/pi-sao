# Artifact: robust release for isolated agents

This artifact accompanies the paper. It contains the defense (the gateway with the release rule), the planner
and quarantined-worker packages, the measurement tools (the paired-replay oracle, the census, the selection
benchmark, the disclosure suite), the raw results of every run in the paper, the cache of the quarantined
model's answers, and the scripts that generate every number, table, and figure from those files.

After installing dependencies, the paper's tables and figure inputs regenerate offline from the recorded results.
Some new model queries in the policy comparisons have no recorded answer. The coverage counts report those rows.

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
| `results/theory/` | Six summaries of the bounded checks used by the paper. |
| `code/scripts/theory/` | `ReleaseFacts.v` and `ExpressionErrors.v` contain the Coq proofs for stable filters, observer traces, short-circuit expression labels and first fatal sites. Run `scripts/theory/check-proofs.sh` from `code/` with Coq 8.20.1. The statements and their scope are in `code/docs/theory/proof.md`, section 9. |

## Setup

From the unpacked artifact root, install the three local Python packages using Python 3.14.

```bash
cd code
python3.14 -m venv .venv
.venv/bin/python -m pip install -e 'third_party/camel[agentdojo]' -e 'gateway[dev]' -e 'bench[dev]'
```

The TypeScript packages used in live runs require Node 22.19 or newer.

## Reproducing the paper's numbers (offline)

Run these commands in `code/`. The export includes a relative link from `code/results` to the bundled data.

```bash
scripts/make-paper-numbers.sh --no-pdf   # every macro and table from the raw results
(cd paper-usenix && sha256sum --check ../../figure-inputs.sha256)
python3 scripts/replay_coverage.py       # matched, missing and unpaired policy outcomes by suite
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
