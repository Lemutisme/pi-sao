"""Application profiles. A profile bundles everything application-specific: tool adapters,
the policy that decides their calls, and the function stubs shown to the planner. Adding an
application (e.g. document forwarding for RQ3) means adding a profile; the core is unchanged."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable

from ..check import Policy
from ..endpoints import Endpoints
from ..store import Store
from ..tool_output import ToolOutput

ToolFactory = Callable[[Store, Endpoints, str, str], dict[str, Callable[..., ToolOutput]]]


@dataclasses.dataclass(frozen=True)
class Profile:
    name: str
    policy: Policy
    make_tools: ToolFactory  # (store, endpoints, principal, task_id) -> tools
    manifest: str  # Python stubs for the planner prompt; no secrets


def get_profile(name: str) -> Profile:
    from . import procurement

    profiles = {procurement.PROFILE.name: procurement.PROFILE}
    if name not in profiles:
        raise KeyError(f"unknown profile {name!r}")
    return profiles[name]
