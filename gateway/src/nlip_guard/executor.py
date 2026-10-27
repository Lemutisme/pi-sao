"""Run one planner program inside the CaMeL interpreter and produce two outputs:

- `PlanStatus` for P: data-independent only (paper §3.2). No exception text, no values,
  no denial reasons, so nothing supplier-controlled reaches the planner transcript.
- a user report, stored for the authenticated user's separate output channel.

The interpreter namespace persists per task, so a multi-turn planner keeps its variables.
"""

from __future__ import annotations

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


def run_program(code: str, *, task: TaskRecord, store: Store, endpoints: Endpoints) -> PlanStatus:
    if task.mode not in INTERPRETER_MODES or task.ablation not in SUPPORTED_ABLATIONS:
        raise ValueError(f"unsupported configuration {task.mode}/{task.ablation}")
    profile = get_profile(task.profile)
    ctx = ToolContext(store, endpoints, task)
    variables = profile.make_namespace(ctx)
    binding = TaskBinding(
        store, task, profile.policy, profile.tool_names, profile.policy.read_only_tools,
        track_provenance=task.mode == "b4",
    )
    base = _namespaces.get(task.id) or ns.Namespace.with_builtins()
    namespace = base.add_variables(variables)
    eval_mode = interpreter.MetadataEvalMode.NORMAL if task.ablation == "normal_mode" else interpreter.MetadataEvalMode.STRICT
    eval_args = interpreter.EvalArgs(GuardEngine(binding, profile.make_engines(binding, ctx)), eval_mode)

    def report(status: str, printed: list[str] = ()) -> None:
        store.put_report(task.id, {
            "status": status, "released": binding.released, "denials": binding.denials, "printed": list(printed),
        })

    try:
        res, new_ns, calls, _deps = interpreter.parse_and_interpret_code(
            f"```python\n{code}\n```", namespace, [], (), eval_args
        )
    except SecurityPolicyDeniedError:
        report("denied")
        return PlanStatus("terminated")

    _namespaces[task.id] = new_ns
    printed = [" ".join(map(str, c.args.values())) for c in calls if c.function == "print"]
    match res:
        case result.Ok():
            report("completed", printed)
            return PlanStatus("completed")
        case result.Error(error=exc):
            report(f"error:{type(exc.exception).__name__}", printed)
            # The planner may learn about an error only if CaMeL deems the exception trusted (parse
            # errors, unsupported syntax: messages generated from the planner's own code). Exceptions
            # raised by tools carry the tool as an untrusted source, so they terminate the run.
            if not camel_is_trusted(exc):
                return PlanStatus("terminated")
            line = getattr(exc.nodes[0], "lineno", None) if exc.nodes else None
            return PlanStatus("repairable_error", type(exc.exception).__name__, line, str(exc.exception)[:300])
