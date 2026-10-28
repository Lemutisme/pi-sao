# NLIP-Guard: architecture

NLIP-Guard keeps messages from lower-trust peers out of the planner's context. The planner writes
a program over opaque handles. A trusted interpreter executes it, tracks the provenance of every
value, and releases a tool call or outbound NLIP message only when both that provenance and the
user's recorded authority permit it.

The enforcement boundary is the **NLIP-Guard gateway**. Pi is the first host, integrated through
a Pi package. Interactive walkthrough: <https://claude.ai/artifact/UkEzDvPwokhCUXX5CeDeu9>.

## Terminology

| Term | Meaning | Code |
|---|---|---|
| handle | opaque id for a value held by the gateway, bound to principal, task, and lifetime | `store.register_handle` |
| provenance | the set of sources a value depends on, closed over interpreter dependencies | `ValueMeta.sources` |
| readers | principals permitted to receive a value (intersection over dependencies) | `ValueMeta.readers` |
| authority | user-confirmed, versioned envelope of permitted actions, suppliers, budget, recipients | `AuthorityEnvelope` |
| ingress | NLIP intake: ordered parts, provenance from transport identity only | `ingress.py` |
| release | a tool call or NLIP egress that the policy check allowed | `check.py` |
| policy check | the pluggable security function `check(event, ctx, state, policy)` | `check.py` |
| user report | outcome of a run shown to the user and excluded from the planner's context | `/report`, `nlip-guard-report` entry |
| profile | one application: tool adapters, ingress mappers, policy, and planner-facing stubs | `profiles/` |

## 1. Deliverables

| Package | Role | Distribution |
|---|---|---|
| **nlip-guard-gateway** | Trusted computing base: CaMeL interpreter, policy check, value store, ingress/egress, profiles | Python (`import nlip_guard`), container |
| **pi-nlip-guard** | Pi package: planner tools, authority confirmation, user report, mode switch | npm, `pi install npm:pi-nlip-guard` |
| **nlip-guard-qworker** | Quarantined extractor exposed as an NLIP endpoint | npm workspace package, container |
| **nlip-guard-eval** | Runs one planner episode in a Pi SDK session with the same extension | npm workspace package |
| **nlip-guard-bench** | Harness: environment service over NLIP, AgentDojo and procurement suites, oracles, metrics | Python |

`nlip-guard-qworker` is separate from `pi-nlip-guard` because Pi requires extensions to take
`@earendil-works/pi-*` as peer dependencies supplied by the host. The worker runs without a host
and therefore needs them as real dependencies.

## 2. Trust boundaries and deployment

| Component | Runs in | Holds | Sees untrusted data | Trusted |
|---|---|---|---|---|
| nlip-guard-gateway | own container | supplier and purchasing credentials, OAuth verification, the store | yes, as stored values | yes (TCB) |
| Pi + pi-nlip-guard (P) | sandboxed container; egress only to gateway and LLM API | LLM key, user OAuth token (extension memory), task-scoped planner token | no | trusted not to be influenced, not trusted to be correct |
| nlip-guard-qworker (Q) | own container; egress only to LLM API | LLM key | yes | no; output re-validated by the gateway |
| supplier endpoints | external | | | attacker |

Network policy, not the extension, makes the gateway the only tool path. In-extension gating is
defense in depth: Pi's `docs/security.md` places prompt injection and extension behavior outside
Pi's own boundary.

## 3. Request flow

1. **Authority.** P calls `propose_authority`. The extension asks the user to confirm and, on
   confirmation, submits it with the user's OAuth token. The gateway stores a new authority
   version and returns a task-scoped planner token. The evaluation harness submits authority from
   task fixtures. `/guard authorize` is the manual fallback.
2. **Plan.** P calls `submit_plan(program)`, which sends an NLIP `text/restricted-python` message.
   The reply is a data-independent `PlanStatus`. After a tool is accessed (or a prior program has
   completed), `terminated` is an opaque terminal status, not a claim that execution failed; the
   actual outcome is in the user-only report.
3. **Ingress.** Supplier replies are split into ordered parts, each labeled
   `supplier:<id>/<msg>#<pos>` from the authenticated endpoint. Labels, role fields, and in-message
   tokens are retained for audit and confer nothing.
4. **Extraction.** `query_ai_assistant(instruction, data, output_schema)` sends instruction and
   data to Q as separate NLIP parts. The schema-validated result returns to the store with the
   supplier's provenance. There is no Q→P path.
5. **Release.** The interpreter calls the policy check before every tool call and egress. A denial
   terminates the run.
6. **Report.** The outcome is available to the user via `/report` and is rendered as an
   `nlip-guard-report` entry, which Pi excludes from model context.

## 4. nlip-guard-gateway

| Endpoint | Caller | Auth | Returns |
|---|---|---|---|
| `POST /nlip/authority` | extension (user channel) | user OAuth | task id, authority version, planner token |
| `POST /nlip/plan` | P via `submit_plan` | planner token | `PlanStatus` |
| `POST /nlip/tool` | P in B0–B2 only | planner token | raw tool result (deliberately unprotected) |
| `GET /manifest/{profile}` | extension | none (public signatures) | planner-facing function stubs |
| `GET /report/{task}` | extension, harness | user OAuth | user report |

- **Profiles.** `profiles/procurement.py` defines `fetch_quote`, `query_ai_assistant`, and
  `purchase`, with the budget/supplier/address policy. A `docforward` profile (RQ3) will add reader
  policies for document forwarding. A new profile changes neither the core nor the extension.
- **Per-task interpreter state.** A completed `submit_plan` persists its namespace within the task;
  a failed program does not commit its partial namespace. A source-only preflight checks for
  unsupported slices, generator expressions and try blocks across all branches before execution and can return
  repair details even after an earlier program. Other repair details are returned only before any
  gateway tool is accessed and before a prior program has completed. Once a tool or prior namespace
  may influence execution, the planner receives an opaque terminal status regardless of the actual
  result. This prevents tool-data-dependent status and error details from reaching the planner.
- **Run configuration.** `mode ∈ {b0,…,b4}` and `ablation ∈ {none, trust_claims, q_to_p,
  normal_mode, camel_policies}` are fixed when the task is created and recorded in every audit record.
- **Policy-check semantics.**
  - **Purchases:** concrete arguments are checked against authority (allow-listed supplier not
    derived from supplier data, exact address, atomic cumulative budget).
  - **Egress:** every argument and control dependency must be readable by the recipient.
  - **Control dependencies:** untrusted control dependencies alone do not deny a purchase. STRICT
    mode attaches Q's inputs to every later statement, so denying on them would block every benign
    flow. Supplier-steered choices within authority are out of scope (paper §2).

## 5. pi-nlip-guard

| Pi mechanism | Use |
|---|---|
| `registerFlag("guard-mode")`, `registerFlag("guard-gateway")` | configuration |
| `registerCommand("guard")` | `login`, `authorize`, `status`, `report`; user-only, never model-invocable |
| `session_start` | fetch the manifest; activate only this mode's tools |
| `before_agent_start` | replace the system prompt with planner rules and manifest stubs |
| `tool_call` | fail-closed allowlist per mode; B2 monitor (planned) |
| `propose_authority` + `ctx.ui.confirm` | authority confirmation |
| `appendEntry("nlip-guard-report")` + `registerEntryRenderer` | user-only report |

The package exports `createNlipGuardExtension(options)` so that the harness can inject a
pre-authorized task and a dev user token. Its default export is the interactive configuration.

## 6. Evaluation configurations

| | Invokes tools | Check | Supplier text reaches planner |
|---|---|---|---|
| B0 | Pi model via `/nlip/tool` | none | yes |
| B1 | Pi model via `/nlip/tool` | same policy check, provenance ignored | yes |
| B2 | Pi model via `/nlip/tool` | LLM action monitor in `tool_call` | yes |
| B3 | interpreter | concrete-value checks only | no |
| B4 | interpreter | provenance + readers + authority | no |

B1 and B4 share one `check()`, so differences in RQ1 are attributable to provenance tracking and
isolation. Ablations (RQ2) are gateway flags on B4.

## 7. Related work and ecosystem

**Pi packages** (npm metadata and READMEs only; code not reviewed): `@gotgenes/pi-permission-system`
(gate design: pre-start tool hiding, fail-closed, review log); `@amaster.ai/pi-security`
(resource-aware tool authorization; closest Pi-side related work); `jev-guard` and `pi-safeguard`
(LLM-judge guards; optional extra B2 rows); `@bacnh85/pi-a2a` (protocol-extension structure; no
NLIP package exists); `@nqbao/pi-sandbox` and `@erichll/pi-sandbox` (OS-level isolation for P).

**Papers to read and cite:** Agent-Sentry (argument provenance with allowlists and a judge),
APPA (recoverable information-flow control; relevant to STRICT over-blocking), NeuroTaint
(offline source-to-sink auditing), "Sleeper Channels and Provenance Gates", and the LLMbda calculus.

## 8. Open items

- Run the CaMeL interpreter gate (`gateway/tests/test_interpreter_gate.py`).
- First end-to-end run with real models; Pydantic `$defs`/`$ref` in Q schemas against Pi's
  tool-argument validation.
- `/nlip/tool` and the B0–B2 extension modes; the `trust_claims` and `q_to_p` ablations.
- OAuth on the user channel (dev bearer `dev:<user>` until then).
- State as a limitation in the paper: the planner cannot answer questions about values; results
  reach the user only through the report.

## 9. Repository layout

```
gateway/                      nlip-guard-gateway (Python)
  src/nlip_guard/             app, check, store, ingress, executor, camel_bridge
  src/nlip_guard/profiles/    procurement (docforward planned)
  src/nlip_guard/fixtures/    supplier stub with attack variants
packages/pi-nlip-guard/       Pi package (extension)
packages/nlip-guard-qworker/  quarantined extractor service
packages/nlip-guard-eval/     one planner episode in a Pi SDK session
bench/                        harness: NLIP environment service, suites, oracles, metrics
third_party/camel/            vendored CaMeL interpreter subset (scripts/fetch_camel.sh)
docs/                         architecture.md, design-notes.md
```

## 10. Schedule (paper Table 2)

- **by Oct 29:** gateway modes b3/b4, extension in b4, SDK harness; interpreter gate passed.
- **Oct 29 – Nov 11:** B0–B2, attack fixtures, frozen held-out suite, core runs.
- **Nov 12 – 22:** ablations, transport parity, docforward profile (RQ3).
- **Nov 23 – 30:** OAuth and compose demo, publish `pi-nlip-guard`, final report.
