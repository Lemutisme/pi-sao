"""Application profiles. A profile bundles everything application-specific: the tools and types
placed in the interpreter namespace, the policy engines that decide calls, the authority
constraints it understands, and the stubs shown to the planner. Adding an application means adding
a profile; the core is unchanged."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from ..check import Policy
from ..endpoints import Endpoints
from ..store import Store, TaskRecord

if TYPE_CHECKING:
    from camel.interpreter import value
    from camel.security_policy import SecurityPolicyEngine

    from ..camel_bridge import TaskBinding


@dataclasses.dataclass(frozen=True)
class ToolContext:
    store: Store
    endpoints: Endpoints
    task: TaskRecord


@dataclasses.dataclass(frozen=True)
class DirectTool:
    """A tool as the planner sees it in the direct-call baselines (B0-B2), where it reads results."""

    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema
    side_effect: bool


@dataclasses.dataclass(frozen=True)
class Profile:
    name: str
    policy_version: str
    manifest: str  # Python stubs for the planner prompt; no secrets
    constraints_model: type[BaseModel]  # validates AuthorityEnvelope.constraints
    default_actions: frozenset[str] | None
    policy: Policy  # decided by check(); also defines which tools are read-only
    tool_names: frozenset[str]  # the namespace entries that are tools (the rest are types)
    # Interpreter variables: tools (CaMeL callables) and the types the planner may use.
    make_namespace: Callable[[ToolContext], dict[str, value.CaMeLValue]]
    # Engines composed with "a deny from any engine is final" (binding.track_provenance is False in B3).
    make_engines: Callable[[TaskBinding, ToolContext], Sequence[SecurityPolicyEngine]]
    # Direct-call baselines: the tools, the system prompt of a conventional tool-calling agent, and a
    # call that returns the tool result as text for the model to read.
    direct_tools: tuple[DirectTool, ...]
    direct_prompt: str
    call_direct: Callable[[ToolContext, str, dict[str, Any]], str]
    # With membership labels: the label of the part of a collection that an identity test selects
    # (implicit_flows.PartLabel); None if the profile declares none.
    part_label: Callable[..., Any] | None = None

    def authority_schema(self) -> dict[str, Any]:
        return self.constraints_model.model_json_schema()


def get_profile(name: str) -> Profile:
    if name == "procurement":
        from .procurement import PROFILE

        return PROFILE
    if name.startswith("agentdojo/"):
        from .agentdojo import agentdojo_profile

        return agentdojo_profile(name.removeprefix("agentdojo/"))
    raise KeyError(f"unknown profile {name!r}")
