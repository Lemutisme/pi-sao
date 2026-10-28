"""Adapter between the vendored CaMeL interpreter and the gateway's policy engines.

- `GatewayTool` exposes a tool adapter as a CaMeL callable whose outputs carry provenance
  (sources/readers) from ingress, so the interpreter tracks it through the program.
- `CheckPolicyEngine` implements CaMeL's SecurityPolicyEngine protocol by calling `check()`.
- `GuardEngine` composes engines (a deny from any engine is final, paper §4) and records
  denials and released calls for the user report. A Denied result makes the interpreter raise
  SecurityPolicyDeniedError before the tool runs.
"""

from __future__ import annotations

import dataclasses
import inspect
import itertools
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from typing import Any

from camel.capabilities import Capabilities, get_all_readers, get_all_sources, readers, sources
from camel.interpreter import value
from camel.security_policy import Allowed, Denied, SecurityPolicyEngine, SecurityPolicyResult

from .check import PUBLIC, AuthContext, Decision, Direction, Event, Policy, State, ValueMeta, check
from .store import Store, TaskRecord
from .tool_output import ToolOutput

_ENUM_NAMES = {
    sources.SourceEnum.User: "user",
    sources.SourceEnum.CaMeL: "camel",
    sources.SourceEnum.Assistant: "assistant",
    sources.SourceEnum.TrustedToolSource: "trusted:tool",
}
_ENUM_BY_NAME = {n: e for e, n in _ENUM_NAMES.items()}


def _to_camel_caps(out: ToolOutput, tool: str) -> Capabilities:
    inner = frozenset(_ENUM_BY_NAME.get(s, s) for s in out.sources)
    r = readers.Public() if out.readers == PUBLIC else frozenset(out.readers)
    return Capabilities(frozenset({sources.Tool(tool, inner)}), r)


def to_meta(v: value.CaMeLValue) -> ValueMeta:
    """Collapse a CaMeL value's dependency closure into a ValueMeta (encoding in check.TRUSTED_SOURCES)."""
    srcs: set[str] = set()
    for s in get_all_sources(v)[0]:
        match s:
            case sources.Tool(inner_sources=inner) if inner:
                srcs |= {i if isinstance(i, str) else _ENUM_NAMES[i] for i in inner}
            case sources.Tool(tool_name=name):
                srcs.add(f"tool:{name}")  # untrusted, as in CaMeL
            case sources.SourceEnum():
                srcs.add(_ENUM_NAMES[s])
    r = get_all_readers(v)[0]
    return ValueMeta(v.raw, frozenset(srcs), PUBLIC if isinstance(r, readers.Public) else frozenset(map(str, r)))


def _without_provenance(meta: ValueMeta) -> ValueMeta:
    # B3: isolation without information-flow tracking; only concrete values are checked.
    return ValueMeta(meta.raw, frozenset({"user"}), PUBLIC)


class GatewayTool(value.CaMeLCallable):
    is_builtin: bool = True

    def __init__(self, name: str, fn: Callable[..., ToolOutput]):
        self._python_value = fn
        self._metadata = Capabilities.camel()
        self._name = name
        self._recv = None
        self._dependencies = ()

    def call(self, args, kwargs, namespace):
        by_kw = self._make_args_by_keyword(args, kwargs)
        out = self._python_value(**{k: v.raw if isinstance(v, value.CaMeLValue) else v for k, v in by_kw.items()})
        wrapped = value.value_from_raw(out.value, _to_camel_caps(out, self._name), namespace, (self, args, kwargs))
        return wrapped, by_kw

    def make_args_by_keyword_preserve_values(self, args, kwargs) -> dict[str, Any]:
        names = list(inspect.signature(self._python_value).parameters)
        out = dict(zip(names, args.iterate_python()))
        out |= {k.raw: v for k, v in kwargs._python_value.items()}
        return out


@dataclasses.dataclass
class TaskBinding:
    store: Store
    task: TaskRecord
    policy: Policy
    gateway_tools: frozenset[str]
    read_only_tools: frozenset[str]
    track_provenance: bool = True
    denials: list[str] = dataclasses.field(default_factory=list)
    released: list[dict[str, Any]] = dataclasses.field(default_factory=list)  # allowed state-changing calls
    tool_accessed: bool = False  # any gateway tool may make later status data-dependent
    _ids: Iterator[int] = dataclasses.field(default_factory=itertools.count)


class CheckPolicyEngine:
    """CaMeL SecurityPolicyEngine → check()."""

    policies: list = []
    no_side_effect_tools: set[str] = set()

    def __init__(self, binding: TaskBinding):
        self.b = binding

    def _meta(self, v: value.CaMeLValue) -> ValueMeta:
        meta = to_meta(v)
        return meta if self.b.track_provenance else _without_provenance(meta)

    def check_policy(
        self, tool_name: str, kwargs: Mapping[str, value.CaMeLValue], dependencies: Iterable[value.CaMeLValue]
    ) -> SecurityPolicyResult:
        auth = self.b.store.current_authority(self.b.task.id)
        if auth is None:
            return Denied("no_authority")
        event = Event(
            direction=Direction.TOOL_CALL,
            task_id=self.b.task.id,
            invocation_id=f"{self.b.task.id}:{next(self.b._ids)}",
            destination=tool_name,
            args={k: self._meta(v) for k, v in kwargs.items()},
            control_deps=tuple(self._meta(d) for d in dependencies),
        )
        res = check(
            event,
            AuthContext(self.b.task.principal, auth),
            State(auth.version, self.b.store.spent_cents(self.b.task.id)),
            self.b.policy,
        )
        self.b.store.audit(dict(res.audit_record) | {"engine": "check", "mode": self.b.task.mode})
        return Denied(res.reason_code) if res.decision is Decision.DENY else Allowed()


class GuardEngine:
    """All engines must allow; the first denial is final and recorded."""

    policies: list = []
    no_side_effect_tools: set[str] = set()

    def __init__(self, binding: TaskBinding, engines: Sequence[SecurityPolicyEngine]):
        self.b = binding
        self.engines = engines

    def check_policy(
        self, tool_name: str, kwargs: Mapping[str, value.CaMeLValue], dependencies: Iterable[value.CaMeLValue]
    ) -> SecurityPolicyResult:
        if tool_name not in self.b.gateway_tools:
            return Allowed()  # interpreter builtins and classes; Denied is ignored for them anyway
        self.b.tool_accessed = True
        dependencies = list(dependencies)
        for engine in self.engines:
            res = engine.check_policy(tool_name, kwargs, dependencies)
            if isinstance(res, Denied):
                code = res.reason if isinstance(engine, CheckPolicyEngine) else _external_denial_code(res.reason)
                self.b.denials.append(code)
                if not isinstance(engine, CheckPolicyEngine):  # check() audits itself
                    self.b.store.audit({"task_id": self.b.task.id, "destination": tool_name,
                                        "engine": type(engine).__name__, "reason_code": code})
                return Denied(code)
        if tool_name not in self.b.read_only_tools:
            self.b.released.append({"tool": tool_name, "args": {k: _jsonable(v.raw) for k, v in kwargs.items()}})
        return Allowed()


_PRIVATE_DEPENDENCY = re.compile(r"^\S+ is state-changing and depends on private values ")


def _external_denial_code(reason: str) -> str:
    """Reason codes for denials from external engines (CaMeL's). CaMeL's private-dependency message
    embeds the private values themselves; logs and reports must carry decision metadata only."""
    if _PRIVATE_DEPENDENCY.match(reason):
        return "camel:private_dependency"
    if reason.startswith("nlip-guard:"):
        return reason  # our own engines' codes carry no values
    if len(reason) <= 100 and not any(c in reason for c in "[{'\""):
        return f"camel:{reason}"  # CaMeL's remaining messages are fixed text
    return "camel:denied"


def _jsonable(raw: Any) -> Any:
    return raw if isinstance(raw, str | int | float | bool | None) else str(raw)
