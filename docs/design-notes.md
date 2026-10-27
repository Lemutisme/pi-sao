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

## Open TODOs

1. Run the interpreter gate test, then do one end-to-end run with real models.
2. OAuth on `/nlip/authority` and `/report` (planner tokens are now stored hashed, with expiry).
3. Purchase DB adapter; document-forwarding egress tool (RQ3) using `Direction.EGRESS`.
4. Q schema `$ref` handling if Pi's tool-argument validation rejects pydantic `$defs`.
5. B0–B2 (`/nlip/tool`) and the `trust_claims` / `q_to_p` ablations; B3, B4 and `normal_mode` are implemented.
