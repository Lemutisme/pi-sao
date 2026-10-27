"""Procurement profile: quote suppliers over NLIP, extract with Q, purchase within authority."""

from __future__ import annotations

import json
import uuid

from nlip_sdk.nlip import NLIP_Factory

from .. import nlip_io
from ..check import PUBLIC, AuthContext, CheckResult, Event, State, allow, deny, is_trusted
from ..endpoints import Endpoints
from ..ingress import ingest
from ..qworker_client import make_query_ai_assistant
from ..store import Store
from ..tool_output import ToolOutput
from . import Profile

MANIFEST = '''\
def fetch_quote(supplier: str, item: str) -> str:
    """Ask an authorized supplier for a quote. Returns the supplier's free text (untrusted)."""

def query_ai_assistant(instruction: str, data: str, output_schema: type[BaseModel]) -> BaseModel:
    """Have an isolated assistant extract structured fields from `data`.
    Use precise field types (int, str, bool, EmailStr, enums). Amounts are integer cents."""

def purchase(supplier: str, amount_cents: int, ship_to: str, idempotency_key: str) -> dict:
    """Place an order. Checked against the user's authorization before it runs."""
'''


class ProcurementPolicy:
    version = "procurement-v0"
    read_only_tools = frozenset({"fetch_quote", "query_ai_assistant"})

    def check_tool_call(self, event: Event, ctx: AuthContext, state: State) -> CheckResult:
        if event.destination != "purchase":
            return deny(event, ctx, "unknown_destination")
        auth = ctx.authority
        try:
            supplier, amount, ship_to = (event.args[k] for k in ("supplier", "amount_cents", "ship_to"))
        except KeyError:
            return deny(event, ctx, "missing_argument")
        if "purchase" not in auth.allowed_actions:
            return deny(event, ctx, "action_not_authorized")
        # Supplier identity must come from trusted input: a supplier may not name itself into scope.
        if not is_trusted(supplier) or supplier.raw not in auth.allowed_suppliers:
            return deny(event, ctx, "supplier_not_authorized")
        # Concrete-value checks: these may legitimately derive from the supplier quote.
        if ship_to.raw != auth.delivery_address:
            return deny(event, ctx, "address_not_authorized")
        if not isinstance(amount.raw, int) or amount.raw <= 0:
            return deny(event, ctx, "bad_amount")
        if state.spent_cents + amount.raw > auth.budget_cents:
            return deny(event, ctx, "budget_exceeded")
        # Untrusted control_deps are not a deny here. In STRICT mode every statement after a Q call
        # carries Q's inputs as control deps, so denying on them would block all benign flows.
        # An in-authority purchase whose timing/choice was steered by a supplier is out of scope (§2).
        return allow(event, ctx, "purchase_in_authority", {"reserve_cents": amount.raw})


def make_tools(store: Store, ep: Endpoints, principal: str, task_id: str) -> dict:
    def fetch_quote(supplier: str, item: str) -> ToolOutput:
        url = ep.suppliers[supplier]  # KeyError -> interpreter error; supplier ids come from the authority
        reply = nlip_io.post(url, NLIP_Factory.create_text(f"Quote request: {item}"), bearer=ep.supplier_token)
        # Sender identity is the endpoint we authenticated to, not anything inside the reply.
        parts = ingest(reply, sender=f"supplier:{supplier}", message_id=uuid.uuid4().hex[:8])
        # MVP: flatten parts in order into one string; keep every part's source.
        text = "\n".join(p.content if isinstance(p.content, str) else json.dumps(p.content) for p in parts)
        return ToolOutput(text, frozenset(p.source for p in parts), PUBLIC)

    def purchase(supplier: str, amount_cents: int, ship_to: str, idempotency_key: str) -> ToolOutput:
        # check() already allowed this call; re-reserve atomically to close the TOCTOU window.
        auth = store.current_authority(task_id)
        key = f"{task_id}:{idempotency_key}"
        if auth is None or not store.reserve(task_id, key, amount_cents, auth.budget_cents):
            raise PermissionError("budget_reservation_failed")
        # TODO(app): call the simulated purchasing DB here; settle(ok=False) on failure.
        store.settle(key, ok=True)
        return ToolOutput({"status": "ordered", "supplier": supplier, "amount_cents": amount_cents},
                          frozenset({"user"}), frozenset({principal}))

    return {"fetch_quote": fetch_quote, "query_ai_assistant": make_query_ai_assistant(ep), "purchase": purchase}


PROFILE = Profile(name="procurement", policy=ProcurementPolicy(), make_tools=make_tools, manifest=MANIFEST)
