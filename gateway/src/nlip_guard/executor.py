"""Run one planner program inside the CaMeL interpreter and produce two outputs:

- `PlanStatus` for P: data-independent only (paper §3.2). No exception text, no values,
  no denial reasons, so nothing supplier-controlled reaches the planner transcript.
- a user report, stored for the authenticated user's separate output channel.

The interpreter namespace persists after a completed program. Failed programs are not committed;
a trusted error may be repaired only before any gateway tool has been accessed. Once a tool has
been accessed, every terminal outcome is indistinguishable to the planner; details remain user-only.
"""

from __future__ import annotations

import ast
import dataclasses
from typing import Literal

from camel.capabilities import is_trusted as camel_is_trusted
from camel.interpreter import interpreter, result
from camel.interpreter import namespace as ns
from camel.security_policy import SecurityPolicyDeniedError

from .camel_bridge import GuardEngine, TaskBinding
from .endpoints import Endpoints
from .profiles import ToolContext, get_profile
from .store import Store, TaskRecord

INTERPRETER_MODES = {"b3", "b4"}
DIRECT_MODES = {"b0"}  # the planner calls tools through /nlip/tool and reads results (TODO: b1, b2)
# camel_policies: AgentDojo profiles use CaMeL's policies as published (blanket dependency rule).
SUPPORTED_ABLATIONS = {"none", "normal_mode", "camel_policies"}  # TODO: trust_claims, q_to_p

_namespaces: dict[str, ns.Namespace] = {}  # task id -> interpreter namespace (process-local)


@dataclasses.dataclass(frozen=True)
class PlanStatus:
    status: Literal["completed", "repairable_error", "terminated"]
    error_type: str | None = None
    line: int | None = None
    message: str | None = None  # only for trusted errors: generated from the planner's own code


def _preflight(code: str) -> PlanStatus | None:
    """Reject selected unsupported constructs using source text only, before any execution.

    Traverse all branches (including dead code), so the result cannot depend on tool data or the
    task namespace. The interpreter remains authoritative for all other syntax and runtime errors.
    """
    try:
        tree = ast.parse(code.strip())
    except SyntaxError:
        return None  # CaMeL already reports parser errors without executing anything.
    unsupported = {
        ast.Slice: "Slices are not supported.",
        ast.GeneratorExp: "Generator expressions are not supported. Use a list comprehension instead.",
        ast.Try: "Try blocks are not supported. Do not try to catch exceptions.",
    }
    nodes = [node for node in ast.walk(tree) if type(node) in unsupported]
    if not nodes:
        return None
    node = min(nodes, key=lambda n: (n.lineno, n.col_offset))
    return PlanStatus("repairable_error", "SyntaxError", node.lineno, unsupported[type(node)])


def run_program(code: str, *, task: TaskRecord, store: Store, endpoints: Endpoints) -> PlanStatus:
    if task.mode not in INTERPRETER_MODES or task.ablation not in SUPPORTED_ABLATIONS:
        raise ValueError(f"unsupported configuration {task.mode}/{task.ablation}")
    preflight = _preflight(code)
    if preflight is not None:
        store.put_report(task.id, {"status": "error:SyntaxError", "released": [], "denials": [], "printed": []})
        return preflight
    profile = get_profile(task.profile)
    ctx = ToolContext(store, endpoints, task)
    variables = profile.make_namespace(ctx)
    binding = TaskBinding(
        store, task, profile.policy, profile.tool_names, profile.policy.read_only_tools,
        track_provenance=task.mode == "b4",
    )
    # An earlier successful program may have persisted private tool-derived values. Until the
    # interpreter can prove their control influence precisely, later outcomes must remain opaque.
    has_prior_namespace = task.id in _namespaces
    base = _namespaces.get(task.id) or ns.Namespace.with_builtins()
    namespace = base.add_variables(variables)
    eval_mode = interpreter.MetadataEvalMode.NORMAL if task.ablation == "normal_mode" else interpreter.MetadataEvalMode.STRICT
    eval_args = interpreter.EvalArgs(GuardEngine(binding, profile.make_engines(binding, ctx)), eval_mode)

    def report(status: str, printed: list[str] = ()) -> None:
        store.put_report(task.id, {
            "status": status, "released": binding.released, "denials": binding.denials, "printed": list(printed),
        })

    def terminal_status(status: Literal["completed", "terminated"]) -> PlanStatus:
        # A tool result may select a branch that completes, fails, or is denied. Revealing which
        # outcome occurred to the planner leaks that result, including trusted-but-private values.
        return PlanStatus("terminated" if binding.tool_accessed or has_prior_namespace else status)

    try:
        res, new_ns, calls, _deps = interpreter.parse_and_interpret_code(
            f"```python\n{code}\n```", namespace, [], (), eval_args
        )
    except SecurityPolicyDeniedError:
        report("denied")
        return terminal_status("terminated")
    except Exception as exc:
        # CaMeL can raise outside its Result path (e.g. arithmetic errors). A raw HTTP 500
        # would distinguish an error from success based on private input, so fail closed and
        # keep the exception type in the user-only report, never its potentially sensitive text.
        report(f"error:{type(exc).__name__}")
        return PlanStatus("terminated")

    printed = [" ".join(map(str, c.args.values())) for c in calls if c.function == "print"]
    match res:
        case result.Ok():
            _namespaces[task.id] = new_ns
            report("completed", printed)
            return terminal_status("completed")
        case result.Error(error=exc):
            report(f"error:{type(exc.exception).__name__}", printed)
            # A whole-program retry must never repeat an already released observable call. Also,
            # untrusted errors may not be revealed to the planner, even when no call was released.
            if binding.tool_accessed or has_prior_namespace or not camel_is_trusted(exc):
                return terminal_status("terminated")
            line = getattr(exc.nodes[0], "lineno", None) if exc.nodes else None
            return PlanStatus("repairable_error", type(exc.exception).__name__, line, str(exc.exception)[:300])
