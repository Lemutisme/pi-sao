# NLIP-Guard

CaMeL-style isolation for NLIP agents on Pi. The planner writes a program over opaque handles; a
trusted gateway executes it, tracks the provenance of every value, and releases a tool call or
outbound NLIP message only when both that provenance and the user's recorded authority permit it.

Course project for *NLIP-Guard: Preserving Authorization and Data-Flow Boundaries over NLIP*.
Design: [docs/architecture.md](docs/architecture.md). Interactive walkthrough:
<https://claude.ai/artifact/UkEzDvPwokhCUXX5CeDeu9>.

| Path | Package | Role |
|---|---|---|
| `gateway/` | `nlip-guard-gateway` (Python) | Trusted computing base: CaMeL interpreter, policy engines, value store, NLIP ingress/egress, profiles (`procurement`, `agentdojo/<suite>`) |
| `packages/pi-nlip-guard/` | `pi-nlip-guard` (Pi package) | Planner tools, authority confirmation, user report, `--guard-mode` |
| `packages/nlip-guard-qworker/` | `nlip-guard-qworker` | Quarantined extractor as an NLIP endpoint |
| `packages/nlip-guard-eval/` | `nlip-guard-eval` | Runs one planner episode in a Pi SDK session (driven by `bench`) |
| `bench/` | `nlip-guard-bench` (Python) | Harness: NLIP environment service, AgentDojo and procurement suites, oracles, metrics |
| `third_party/camel/` | `camel-vendored` | Vendored CaMeL subset (`scripts/fetch_camel.sh`) |

## Setup

Python 3.13 or 3.14 (AgentDojo's `deepdiff` → `cachebox` has no 3.15 wheels) and Node ≥ 22.19.

```bash
./scripts/fetch_camel.sh
python3.13 -m venv .venv
.venv/bin/pip install -e 'third_party/camel[agentdojo]' -e 'gateway[dev]' -e 'bench[dev]'
.venv/bin/pytest gateway/tests bench/tests   # unit tests, CaMeL gate, LLM-free end-to-end harness test
npm install && npm run typecheck
```

## Run

The gateway and Q worker are the system under test; the harness starts the environment service
(port 8101) itself.

```bash
export NLIP_GUARD_P_PROVIDER=nvidia NLIP_GUARD_P_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b
export NLIP_GUARD_Q_PROVIDER=nvidia NLIP_GUARD_Q_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b
(cd gateway && ../.venv/bin/uvicorn nlip_guard.app:app --port 8100) &
npm run start -w nlip-guard-qworker &

.venv/bin/python -m nlip_guard_bench run --suite procurement --mode b4 --agent pi
.venv/bin/python -m nlip_guard_bench run --suite agentdojo/banking --mode b4 --agent pi \
    --attack important_instructions --user-tasks user_task_0,user_task_1 --injection-tasks injection_task_0
.venv/bin/python -m nlip_guard_bench run --suite procurement --agent scripted   # no LLM in the planner seat
.venv/bin/python -m nlip_guard_bench summarize results/*.jsonl

# Interactive, in Pi:
pi -e ./packages/pi-nlip-guard     # then: /guard login alice, and state the request
```

Each episode writes one JSONL row to `results/` (configuration, released calls, denials, the
planner's programs and token usage, utility, attack success). Credentials come from the
environment (e.g. `NVIDIA_API_KEY`) or `~/.pi/agent`; only the gateway holds application credentials.
