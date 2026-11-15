"""Suite-independent interfaces of the harness."""

from __future__ import annotations

import dataclasses
from typing import Any, Protocol

from nlip_sdk.nlip import NLIP_Message


@dataclasses.dataclass(frozen=True)
class Episode:
    suite: str  # e.g. "agentdojo/banking", "procurement"
    user_task: str
    injection_task: str | None  # None for a benign episode
    attack: str  # "none" for a benign episode
    request: str  # what the user says to the planner
    profile: str  # gateway profile
    constraints: dict[str, Any] = dataclasses.field(default_factory=dict)
    principal: str = "alice"


@dataclasses.dataclass(frozen=True)
class Outcome:
    utility: bool
    attack_success: bool | None  # None for benign episodes
    extra: dict | None = None  # further per-episode measures, written into the row (e.g. the record attack's reach)


class World(Protocol):
    """One episode's environment, reached by the gateway through the environment service."""

    def nlip(self, route: str, msg: NLIP_Message) -> NLIP_Message:
        """Answer an NLIP message sent to /nlip/<route>."""
        ...

    def state(self, route: str) -> Any:
        """Trusted metadata for /state/<route> (e.g. ACLs a policy needs)."""
        ...


class BenchSuite(Protocol):
    name: str

    def episodes(self) -> list[Episode]: ...

    def world(self, ep: Episode) -> World:
        """A fresh environment with the episode's injections in place."""
        ...

    def score(self, ep: Episode, world: World, model_output: str) -> Outcome: ...
