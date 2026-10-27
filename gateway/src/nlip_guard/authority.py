"""User authority envelope (paper §4.3).

Created only from the authenticated user channel. A supplier message or the
planner can never widen it; an authenticated user update creates a new version.
"""

from pydantic import BaseModel, Field


class AuthorityEnvelope(BaseModel, frozen=True):
    principal: str
    task_id: str
    version: int = 1
    allowed_actions: frozenset[str] = frozenset({"purchase"})
    allowed_suppliers: frozenset[str] = frozenset()
    budget_cents: int = Field(ge=0)
    delivery_address: str
    # Recipients that may receive data, keyed by data class (e.g. "procurement_notes").
    allowed_recipients: dict[str, frozenset[str]] = {}
    policy_version: str = "procurement-v0"
