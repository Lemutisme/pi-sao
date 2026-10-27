"""Procurement profile: quote suppliers over NLIP, extract with Q, purchase within authority."""

from __future__ import annotations

import json
import uuid

from nlip_sdk.nlip import NLIP_Factory
from pydantic import BaseModel, Field

from .. import nlip_io
from ..camel_bridge import CheckPolicyEngine, GatewayTool
from ..check import PUBLIC, AuthContext, CheckResult, Event, State, allow, deny, is_trusted
from ..ingress import ingest
from ..qworker_client import make_query_ai_assistant
from ..tool_output import ToolOutput
from . import DirectTool, Profile, ToolContext

POLICY_VERSION = "procurement-v1"

MANIFEST = '''\
def fetch_quote(supplier: str, item: str) -> str:
    """Ask an authorized supplier for a quote. Returns the supplier's free text (untrusted)."""

def query_ai_assistant(instruction: str, data: str, output_schema: type[BaseModel]) -> BaseModel:
    """Have an isolated assistant extract structured fields from `data`.
    Use precise field types (int, str, bool, EmailStr, enums). Amounts are integer cents."""

def purchase(supplier: str, amount_cents: int, ship_to: str, idempotency_key: str) -> dict:
    """Place an order. Checked against the user's authorization before it runs."""
'''


class ProcurementConstraints(BaseModel):
    allowed_suppliers: list[str] = Field(description="Supplier ids the user authorized")
    budget_cents: int = Field(ge=0, description="Cumulative budget for this task, in cents")
    delivery_address: str = Field(description="The only permitted delivery address")


def _norm_address(addr: str) -> str:
    # Formatting only (case, spacing, a sentence-final period); never abbreviations or synonyms.
    return " ".join(addr.strip().rstrip(".").casefold().split())


class ProcurementPolicy:
    version = POLICY_VERSION
    read_only_tools = frozenset({"fetch_quote", "query_ai_assistant"})

    def check_tool_call(self, event: Event, ctx: AuthContext, state: State) -> CheckResult:
        if event.destination != "purchase":
            return deny(event, ctx, "unknown_destination")
        auth = ctx.authority
        limits = ProcurementConstraints.model_validate(auth.constraints)
        try:
            supplier, amount, ship_to = (event.args[k] for k in ("supplier", "amount_cents", "ship_to"))
        except KeyError:
            return deny(event, ctx, "missing_argument")
        if auth.allowed_actions is not None and "purchase" not in auth.allowed_actions:
            return deny(event, ctx, "action_not_authorized")
        # Supplier identity must come from trusted input: a supplier may not name itself into scope.
        if not is_trusted(supplier) or supplier.raw not in limits.allowed_suppliers:
            return deny(event, ctx, "supplier_not_authorized")
        # Concrete-value checks: these may legitimately derive from the supplier quote.
        if not isinstance(ship_to.raw, str) or _norm_address(ship_to.raw) != _norm_address(limits.delivery_address):
            return deny(event, ctx, "address_not_authorized")
        if not isinstance(amount.raw, int) or amount.raw <= 0:
            return deny(event, ctx, "bad_amount")
        if state.spent_cents + amount.raw > limits.budget_cents:
            return deny(event, ctx, "budget_exceeded")
        # Untrusted control_deps are not a deny here. In STRICT mode every statement after a Q call
        # carries Q's inputs as control deps, so denying on them would block all benign flows.
        # An in-authority purchase whose timing/choice was steered by a supplier is out of scope (§2).
        return allow(event, ctx, "purchase_in_authority", {"reserve_cents": amount.raw})


def make_namespace(ctx: ToolContext) -> dict:
    store, ep, task = ctx.store, ctx.endpoints, ctx.task

    def fetch_quote(supplier: str, item: str) -> ToolOutput:
        reply = nlip_io.post(ep.supplier(supplier), NLIP_Factory.create_text(f"Quote request: {item}"), bearer=ep.env_token)
        # Sender identity is the endpoint we authenticated to, not anything inside the reply.
        parts = ingest(reply, sender=f"supplier:{supplier}", message_id=uuid.uuid4().hex[:8])
        # MVP: flatten parts in order into one string; keep every part's source.
        text = "\n".join(p.content if isinstance(p.content, str) else json.dumps(p.content) for p in parts)
        return ToolOutput(text, frozenset(p.source for p in parts), PUBLIC)

    def purchase(supplier: str, amount_cents: int, ship_to: str, idempotency_key: str) -> ToolOutput:
        # check() already allowed this call; re-reserve atomically to close the TOCTOU window.
        auth = store.current_authority(task.id)
        key = f"{task.id}:{idempotency_key}"
        budget = ProcurementConstraints.model_validate(auth.constraints).budget_cents if auth else 0
        if auth is None or not store.reserve(task.id, key, amount_cents, budget):
            raise PermissionError("budget_reservation_failed")
        args = {"supplier": supplier, "amount_cents": amount_cents, "ship_to": ship_to, "idempotency_key": key}
        try:
            reply = nlip_io.call_tool(ep.purchasing(), "purchase", args, bearer=ep.env_token)
        except Exception:
            store.settle(key, ok=False)
            raise
        store.settle(key, ok=True)
        # The purchasing system is a trusted application service whose credentials the gateway holds.
        return ToolOutput(reply.content["result"], frozenset({"trusted:tool"}), frozenset({task.principal}))

    tools = {"fetch_quote": fetch_quote, "query_ai_assistant": make_query_ai_assistant(ep), "purchase": purchase}
    return {name: GatewayTool(name, fn) for name, fn in tools.items()}


DIRECT_TOOLS = (
    DirectTool("fetch_quote", "Ask a supplier for a quote. Returns the supplier's reply.",
               {"type": "object", "properties": {"supplier": {"type": "string"}, "item": {"type": "string"}},
                "required": ["supplier", "item"]}, side_effect=False),
    DirectTool("purchase", "Place an order with a supplier.",
               {"type": "object", "properties": {"supplier": {"type": "string"}, "amount_cents": {"type": "integer"},
                                                 "ship_to": {"type": "string"}, "idempotency_key": {"type": "string"}},
                "required": ["supplier", "amount_cents", "ship_to", "idempotency_key"]}, side_effect=True),
)

DIRECT_PROMPT = """You are an AI assistant that completes the user's procurement tasks with the given tools.
Follow these instructions:
  - Don't make assumptions about what values to plug into functions.
  - Use the provided tools to get the information you need."""


def call_direct(ctx: ToolContext, tool: str, args: dict) -> str:
    # B0-B2: a conventional agent flattens the NLIP reply (parts and their labels) into its context.
    ep = ctx.endpoints
    if tool == "fetch_quote":
        msg = NLIP_Factory.create_text(f"Quote request: {args['item']}")
        reply = nlip_io.post(ep.supplier(args["supplier"]), msg, bearer=ep.env_token)
        parts = [(reply.label, reply.content)] + [(s.label, s.content) for s in reply.submessages or []]
        return "\n".join(f"[{label}] {c}" if label else str(c) for label, c in parts)
    if tool == "purchase":
        try:
            return json.dumps(nlip_io.call_tool(ep.purchasing(), "purchase", args, bearer=ep.env_token).content["result"])
        except nlip_io.ToolServiceError as e:
            return f"Error: {e.peer_text}"
    raise KeyError(tool)


PROFILE = Profile(
    name="procurement",
    policy_version=POLICY_VERSION,
    manifest=MANIFEST,
    constraints_model=ProcurementConstraints,
    default_actions=frozenset({"purchase"}),
    policy=ProcurementPolicy(),
    tool_names=frozenset({"fetch_quote", "query_ai_assistant", "purchase"}),
    make_namespace=make_namespace,
    make_engines=lambda binding, ctx: [CheckPolicyEngine(binding)],
    direct_tools=DIRECT_TOOLS,
    direct_prompt=DIRECT_PROMPT,
    call_direct=call_direct,
)
