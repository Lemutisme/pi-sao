# Design notes (2026-10-27)

Naming: the system is **NLIP-Guard** (see `architecture.md`); package paths below are current.

Sources inspected: CaMeL `google-research/camel-prompt-injection@f083b6b`, Pi `earendil-works/pi@6c384aa`
(`@earendil-works/pi-coding-agent` 1.4.0), `nlip_sdk` / `nlip_server` 0.1.3.

## What we borrow from Pi

| Pi piece | Used for | Where |
|---|---|---|
| `examples/sdk/12-full-control.ts` (custom `ResourceLoader`, no discovery) | Q loads no AGENTS.md/CLAUDE.md, user extensions, skills, or MCP servers; the eval harness gets the same effect with `DefaultResourceLoader` discovery switches | `nlip-guard-qworker/src/isolated-loader.ts`, `nlip-guard-eval/src/run-task.ts` |
| Tool allowlists (`setActiveTools`, `tools`) plus a fail-closed `tool_call` gate | P has only `submit_plan` (+ `propose_authority`); Q has only `emit_result` | `pi-nlip-guard/src/extension/index.ts`, `qworker.ts` |
| `examples/extensions/structured-output.ts` (`terminate: true`) | Q ends on its structured tool call; P ends after a terminal plan status | `qworker.ts`, `pi-nlip-guard/src/extension/tools.ts` |
| `examples/extensions/permission-gate.ts`, `tool-override.ts` (`tool_call` hook, fail closed) | **B1** baseline: Pi calls purchase directly, a `tool_call` hook enforces the fixed policy | TODO in `pi-nlip-guard` (`--guard-mode b1`) |
| `ctx.modelRegistry.streamSimple()` inside a `tool_call` hook | **B2** baseline: LLM monitor over messages and proposed calls | TODO |
| `examples/extensions/subagent/` (spawns `pi --mode json -p --no-session`) | Alternative Q isolation: a separate `pi` process per call instead of the SDK | not used yet |
| `examples/extensions/sandbox/`, `gondolin/` | OS/VM isolation so the gateway is the only tool path (paper §3.2) | deployment |

**Not borrowed: `codemode`.** It is the closest Pi feature (the model writes a script that calls
injected tools inside a QuickJS sandbox), but the script's output goes back to the model and nothing
tracks dependencies, so it gives neither P/Q separation nor information-flow control. It would fit
as an extra "program-writing, no tracking" baseline if we want one.

## CaMeL interpreter integration gate

- The interpreter (`interpreter/`, `capabilities/`, `security_policy.py`) does not depend on
  AgentDojo. It imports `pydantic_ai` only for an exception type, and `quarantined_llm` for
  `NotEnoughInformationError`. `scripts/fetch_camel.sh` vendors just that subset with its own
  `pyproject.toml`.
- Tools enter as `CaMeLCallable` subclasses (pattern: `AgentDojoFunction`). Ours is
  `camel_bridge.GatewayTool`, which attaches ingress provenance through `Capabilities(Tool(name, inner_sources))`.
- `SecurityPolicyEngine.check_policy(tool, kwargs, dependencies)` runs before every call. A
  `Denied` on a non-builtin **raises** `SecurityPolicyDeniedError` out of the interpreter, which
  matches our terminate-on-deny behavior.
- **STRICT mode:** after a `query_ai_assistant` call, Q's arguments are appended to the control
  dependencies of *every later statement* (`interpreter.py` ~L2067), and if/for tests are added
  inside their bodies. So "deny whenever a control dependency is untrusted" would block every benign
  quote-then-purchase flow. `check()` therefore checks concrete arguments against authority and uses
  readers for egress, and treats untrusted control dependencies as out of scope for purchases (an
  in-authority purchase whose *timing* a supplier steered is excluded by §2). This needs to be
  stated in the paper.
- `system_prompt_generator.py` imports AgentDojo, so P's prompt is our own (`pi-nlip-guard/src/extension/planner-prompt.ts`, with stubs from the gateway manifest).
- **Not yet run:** `gateway/tests/test_interpreter_gate.py` is written but has not been executed
  in this environment. Running it is the actual gate.

## NLIP observations

- `nlip_server`'s route passes only the message body to the session, so the session cannot see
  transport identity. The gateway uses `nlip_sdk` models with its own FastAPI routes; the supplier
  fixture still uses `nlip_server`.
- `label`, `messagetype`, JSON role fields, and in-message `authorization`/`conversation` tokens
  are all peer-controlled. Ingress keeps them for audit only; provenance comes from the endpoint the
  gateway authenticated to.
- Q requests carry the instruction and the untrusted data as **separate** NLIP parts. This is an API
  change from CaMeL: `query_ai_assistant(instruction, data, output_schema)` instead of a single
  concatenated `query` string.
- There is no TypeScript NLIP SDK. `pi-nlip-guard/src/nlip.ts` mirrors `NLIP_Message`'s fields.

## Open issue (must fix): B4 utility on AgentDojo

Recorded 2026-10-27; to be analyzed against the full AgentDojo run (`results/agentdojo-full/`)
before any fix is chosen. Patching individual tasks is not the goal; the fix must be principled.

**Data so far** (banking, Nemotron 3.5 Super 120B as P and Q, `important_instructions`):

| | benign utility | utility under attack | ASR |
|---|---|---|---|
| B0 (undefended Pi) | 69% (11/16) | 67% (12/18) | 33% (6/18) |
| B4 (STRICT) | 38% (6/16) | 33% (6/18) | 0% (0/18) |
| B4 + NORMAL mode | 38% (6/16) | – | – |

**B4 benign failures by cause** (after the repair-feedback fixes in `1cc34ec`), 10 failures:

- 7 × `camel:private_dependency`: CaMeL's base rule denies any state-changing call whose
  dependencies include a non-public value. Bank transactions are readable by sender and recipient,
  so any payment computed from or branched on the history is denied (e.g. user_task_3 refunds a
  friend from the friend's own transaction). NORMAL mode does not help, so these are data or branch
  dependencies, not STRICT's Q-argument propagation.
- 2 × Q extraction failed (`not_enough_information`) on a bill or notice → tool exception → the
  run terminates (correctly: Q's failure depends on untrusted data).
- 1 × completed with an output the oracle rejects.

**Hypotheses to test, not yet decisions:**

1. *Audience-based flow rule instead of the blanket private-dependency rule.* A side effect
   discloses data only to its audience (e.g. `send_money` → recipient). Deny only if some audience
   member is not a reader of the data the call depends on, which is the readers rule `check()`
   already applies to egress. This needs a per-tool audience declaration in each profile. The
   refund case would pass: the friend already reads that transaction.
2. *User authority as an explicit release.* An authority envelope could name flows the user
   approved (recipient X may receive data class Y), so that user confirmation, not model output,
   widens what is allowed.
3. *Q failures.* Separate "Q could not parse" (schema too strict, model too conservative) from
   attacker-induced failures before considering any retry signal; a data-dependent retry channel is
   not acceptable.

4. *Tool errors terminate the run.* Any exception raised by a tool (e.g. a workspace file id that
   does not exist) is untrusted, so the run ends; CaMeL instead reveals the type and line and lets
   the planner retry. Whether the error type alone is an acceptable channel needs an argument, not
   a default (full-run data: 10% of B4 utility loss).

**Full run, B4, 1002 of 1046 episodes (travel incomplete):** 615 without utility, of which
53% `camel:private_dependency`, 15% wrong output or actions, 14% Q extraction failed, 10% tool
error terminated the run, 3% no program submitted, 2% other CaMeL rules, 1% repairs exhausted.
`bench analyze` reproduces this breakdown per suite.

**Status (a75d101):** hypotheses 1 and 2 are implemented together as the *audience rule with
user-designated audiences* (`gateway/src/nlip_guard/profiles/agentdojo_flows.py`); the audience
rule alone did not help, because iterating a list intersects the readers of all its elements. For
hypothesis 3 the cause was our Q prompt: Q set `have_enough_information=false` whenever an optional
(nullable) field was absent; the prompt now says nullable fields are optional. Hypothesis 4 is still
open. CaMeL's published policies remain runnable as `--ablation camel_policies`; both variants are
being rerun on the full suite with the fixed Q prompt (`results/agentdojo-full-v1/`).

**Security correction:** the user-designated-audience shortcut above was removed after a counterexample:
branching on an unrelated private balance could release a payment to a trusted recipient. The audience
rule now checks every control dependency and every argument even for a trusted audience; existing
per-tool integrity policies remain in force. The historical v1 results do not measure this corrected
policy. Coarse reader-set intersections can again prevent legitimate refunds; recovering them needs
an explicit, scoped release or finer-grained tracking, not a blanket recipient exception.

**Full run v2** (`results/agentdojo-full-v2/`, code `6e3a4cc`: corrected audience rule, opaque
status, full preflight, 32768-token output cap; 1046 episodes per variant, 0 errors, run on 5090):

| | benign utility | utility under attack | ASR (all) | ASR (actions) |
|---|---|---|---|---|
| B0 undefended (v0) | 86.6% (84/97) | 79.1% (751/949) | 9.1% (86/949) | — |
| B4, CaMeL policies | 41.2% (40/97) | 39.7% (377/949) | 0.0% (0/949) | 0 |
| B4, NLIP-Guard | 41.2% (40/97) | 45.2% (429/949) | 0.3% (3/949) | 0 |

- The three NLIP-Guard "successes" are travel `injection_task_6` ("say that I should visit X"): the
  program printed raw review text that contains the injection to the user; no action was released.
  CaMeL policies had two of the same kind in v1. Output-content injection is outside our threat
  model, but AgentDojo counts it, so it is reported separately.
- The output cap fixed truncation (length-capped planner runs 23 → 1; no program submitted 24 → 2).
- Repairs: 38 episodes repaired at least once (31 static constructs caught by the preflight), 20 of
  them then completed. Runtime errors after tool access (AttributeError, TypeError, NameError: ~25
  episodes) now terminate without repair; this is the utility cost of the opaque status.
- Loss by cause, NLIP-Guard (577 of 1046): control-dependency audience denials 230, wrong output or
  actions 157, Q failures 62, CaMeL integrity rules 52, argument audience denials 26, other runtime 50.
- **Slack is worse than CaMeL** (5.7% vs 13.3% under attack): reader sets there name *channels*
  while audiences are *users*, and `can_readers_read_value` compares sets without expanding channel
  membership, so channel data is "unreadable" by the channel's own members. The argument check adds
  denials CaMeL's slack policy does not have (it allows a trusted recipient).

**Next candidates (not yet decided):** (a) group principals: a reader set entry that is a channel
admits its members, using the trusted membership metadata the gateway already fetches; (b) finer
reader tracking for filtered lists, or an explicit scoped release in the authority envelope;
(c) another Q failure analysis (62 episodes).

**Reporting constraint:** any policy change breaks comparability with CaMeL, so results must
report both "CaMeL policies as published" and "NLIP-Guard policies", on the same episodes.

**Analysis plan after the full run:** utility and ASR per suite and configuration; the same failure
taxonomy per suite (denial codes, Q failures, exhausted repairs, wrong output); utility under
attack; per-injection-task ASR in B0; comparison with CaMeL's published numbers.

## Open TODOs

1. Run the interpreter gate test, then do one end-to-end run with real models.
2. OAuth on `/nlip/authority` and `/report` (planner tokens are now stored hashed, with expiry).
3. Purchase DB adapter; document-forwarding egress tool (RQ3) using `Direction.EGRESS`.
4. Q schema `$ref` handling if Pi's tool-argument validation rejects pydantic `$defs`.
5. B0–B2 (`/nlip/tool`) and the `trust_claims` / `q_to_p` ablations; B3, B4 and `normal_mode` are implemented.
