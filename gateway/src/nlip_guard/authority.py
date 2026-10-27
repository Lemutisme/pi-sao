"""User authority envelope (paper §4.3).

Created only from the authenticated user channel. A peer message or the planner can never widen
it; an authenticated user update creates a new version. The envelope is application-independent:
each profile defines and validates its own `constraints` (e.g. procurement's budget).
"""

from typing import Any

from pydantic import BaseModel


class AuthorityEnvelope(BaseModel, frozen=True):
    principal: str
    task_id: str
    version: int = 1
    policy_version: str
    allowed_actions: frozenset[str] | None = None  # None: whatever the profile's policy permits
    constraints: dict[str, Any] = {}
