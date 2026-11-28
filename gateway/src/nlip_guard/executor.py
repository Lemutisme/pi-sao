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
import os
from typing import Literal

from camel.capabilities import is_trusted as camel_is_trusted
from camel.capabilities import is_public
from camel.interpreter import interpreter, result
from camel.interpreter import namespace as ns
from camel.security_policy import SecurityPolicyDeniedError

from .camel_bridge import GuardEngine, TaskBinding
from .endpoints import Endpoints
from .implicit_flows import (DenialRecorder, continue_on_denial, element_precision, exact_equality,
                             expression_control, hybrid_control, membership_labels, release_placement,
                             sticky_control, attempt_placement, uniform_loops, labeled_writes, skip_all_errors,
                             uniform_comprehensions)
from .profiles import ToolContext, get_profile
from .profiles.agentdojo_flows import (action_keeps, audience_attempts, designation_by_value, history_filter,
                                       request_designated, robustly_trusted, whole_call)
from .store import Store, TaskRecord

INTERPRETER_MODES = {"b3", "b4"}
DIRECT_MODES = {"b0"}  # the planner calls tools through /nlip/tool and reads results (TODO: b1, b2)
# camel_policies: AgentDojo profiles use CaMeL's policies as published (blanket dependency rule).
# sticky_control: NLIP-Guard's policies, with branch conditions kept in the control context (implicit_flows).
# robust_release: sticky control, denial without termination, and robust release of private values to
# user-designated audiences (agentdojo_flows.check_with_robust_release).
# robust_release_elements: robust_release with element precision for containers (implicit_flows).
# robust_release_hybrid: robust_release_elements with hybrid control in place of sticky control.
# robust_release_membership: robust_release_hybrid with membership labels for the lists tools return, control
# flow inside expressions tracked, and exact equality (implicit_flows). This is NLIP-Guard v3.
SUPPORTED_ABLATIONS = {"none", "normal_mode", "camel_policies", "sticky_control", "robust_release",
                       "robust_release_elements", "robust_release_hybrid",
                       "robust_release_membership"}  # TODO: trust_claims, q_to_p

_namespaces: dict[str, ns.Namespace] = {}  # task id -> interpreter namespace (process-local)


@dataclasses.dataclass(frozen=True)
class PlanStatus:
    status: Literal["completed", "repairable_error", "terminated"]
    error_type: str | None = None
    line: int | None = None
    message: str | None = None  # only for trusted errors: generated from the planner's own code


# Constructs CaMeL's interpreter rejects whatever the data, with its own messages
# (interpreter.camel_eval). ImportFrom is absent on purpose: CaMeL accepts it for names already in
# the namespace, so rejecting it from source alone would depend on, and could be stricter than, state.
_UNSUPPORTED: dict[type[ast.AST], str] = {
    ast.Slice: "Slices are not supported.",
    ast.GeneratorExp: "Generator expressions are not supported. Use a list comprehension instead.",
    ast.Try: "Try blocks are not supported. Do not try to catch exceptions.",
    ast.While: "While statements are not supported. Use a for loop instead.",
    ast.Break: "Break statements are not supported.",
    ast.Continue: "Continue statements are not supported.",
    ast.Match: "Match statements are not supported.",
    ast.Lambda: "Defining lambda functions is not supported. Use a list comprehension or a for loop.",
    ast.FunctionDef: "Function definitions are not supported.",
    ast.Return: "Return statements are not supported.",
    ast.Yield: "Yield statements are not supported.",
    ast.YieldFrom: "Yield from statements are not supported.",
    ast.Assert: "Assert statements are not supported.",
    ast.Delete: "Delete statements are not supported.",
    ast.With: "Context managers are not supported.",
    ast.AsyncFor: "Async is not supported.",
    ast.AsyncWith: "Async is not supported.",
    ast.AsyncFunctionDef: "Async is not supported.",
    ast.Await: "Async is not supported.",
    ast.Global: "Global statements are not supported.",
    ast.Nonlocal: "Nonlocal statements are not supported.",
    ast.Import: "You can't import modules; everything described in the system prompt is already available.",
}


def _class_body_problems(tree: ast.AST) -> list[tuple[ast.AST, str]]:
    """CaMeL's field rules for `class X(BaseModel)` bodies (interpreter._parse_data_value_fields)."""
    problems: list[tuple[ast.AST, str]] = []
    for cls in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
        for stmt in cls.body:
            if not isinstance(stmt, ast.AnnAssign):
                problems.append((stmt, "only field definitions are supported in class definitions."))
            elif not isinstance(stmt.target, ast.Name):
                problems.append((stmt, "cannot assign an attribute or a subscript in class definitions."))
            elif stmt.value is not None:
                problems.append((stmt, "cannot specify default values for fields in class definitions; "
                                       "write `x: T | None` for an optional field."))
    return problems


def _preflight(code: str) -> PlanStatus | None:
    """Reject unsupported constructs using source text only, before any execution.

    Traverse all branches (including dead code), so the result cannot depend on tool data or the
    task namespace. A construct found here would otherwise surface at run time, possibly after a tool
    call, when the planner may only learn an opaque terminal status. The interpreter remains
    authoritative for all other syntax and runtime errors.
    """
    try:
        tree = ast.parse(code.strip())
    except SyntaxError:
        return None  # CaMeL already reports parser errors without executing anything.
    problems = [(n, _UNSUPPORTED[type(n)]) for n in ast.walk(tree) if type(n) in _UNSUPPORTED]
    problems += _class_body_problems(tree)
    if not problems:
        return None
    node, message = min(problems, key=lambda p: (p[0].lineno, p[0].col_offset))
    return PlanStatus("repairable_error", "SyntaxError", node.lineno, message)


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
    engine = GuardEngine(binding, profile.make_engines(binding, ctx))
    robust = task.ablation.startswith("robust_release")
    membership = task.ablation == "robust_release_membership"
    hybrid = task.ablation == "robust_release_hybrid" or membership
    eval_args = interpreter.EvalArgs(DenialRecorder(engine) if robust else engine, eval_mode)

    def report(status: str, printed: list[str] = ()) -> None:
        store.put_report(task.id, {
            "status": status, "released": binding.released, "denials": binding.denials, "printed": list(printed),
        })

    def terminal_status(status: Literal["completed", "terminated"]) -> PlanStatus:
        # A tool result may select a branch that completes, fails, or is denied. Revealing which
        # outcome occurred to the planner leaks that result, including trusted-but-private values.
        return PlanStatus("terminated" if binding.tool_accessed or has_prior_namespace else status)

    try:
        with sticky_control(task.ablation == "sticky_control" or (robust and not hybrid)), \
                continue_on_denial(robust), hybrid_control(hybrid), \
                element_precision(task.ablation == "robust_release_elements" or hybrid), \
                membership_labels(membership, profile.part_label), expression_control(membership), \
                exact_equality(membership), \
                history_filter(membership and os.environ.get("NLIP_GUARD_HISTORY_FILTER") == "1"), \
                request_designated(membership and os.environ.get("NLIP_GUARD_REQUEST_DESIGNATION") == "1"), \
                designation_by_value(code if membership and os.environ.get("NLIP_GUARD_REQUEST_DESIGNATION") == "1"
                                     else None), \
                release_placement(  # every non-public condition here: the gateway does not know the user's ids
                    frozenset(profile.tool_names) - frozenset(profile.policy.read_only_tools)
                    if membership and os.environ.get("NLIP_GUARD_REQUEST_DESIGNATION") == "1" else None,
                    # every non-public or untrusted condition (P2); trust without the user's identities is
                    # conservative, so more conditions are kept
                    lambda v: not is_public(v) or not robustly_trusted(v)), \
                whole_call(membership and os.environ.get("NLIP_GUARD_REQUEST_DESIGNATION") == "1"), \
                attempt_placement(membership and os.environ.get("NLIP_GUARD_REQUEST_DESIGNATION") == "1"), \
                uniform_loops(membership and os.environ.get("NLIP_GUARD_REQUEST_DESIGNATION") == "1"), \
                labeled_writes(frozenset(profile.tool_names)
                               if membership and os.environ.get("NLIP_GUARD_REQUEST_DESIGNATION") == "1" else None,
                               robustly_trusted), \
                audience_attempts(membership and os.environ.get("NLIP_GUARD_REQUEST_DESIGNATION") == "1"), \
                action_keeps(membership and os.environ.get("NLIP_GUARD_REQUEST_DESIGNATION") == "1"), \
                skip_all_errors(membership and os.environ.get("NLIP_GUARD_REQUEST_DESIGNATION") == "1"), \
                uniform_comprehensions(membership and os.environ.get("NLIP_GUARD_REQUEST_DESIGNATION") == "1"):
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
