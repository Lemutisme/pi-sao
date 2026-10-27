"""The pluggable security function (paper §4).

    check(event, authenticated_context, state, policy)
        -> decision, reason_code, state_delta, audit_record

Framework-independent on purpose: it sees plain `ValueMeta` records, never
CaMeL objects. `camel_bridge.py` is the adapter that turns interpreter values
into `ValueMeta`; another tracker could supply the same records.

This module holds what every profile shares: binding to the current authority,
the egress readers rule, and the fail-closed default. Tool-specific rules live
in a profile's `Policy` (see `profiles/`).
"""

from __future__ import annotations

import dataclasses
import enum
from collections.abc import Mapping
from typing import Any, Literal, Protocol

from .authority import AuthorityEnvelope

PUBLIC: Literal["public"] = "public"
Readers = frozenset[str] | Literal["public"]

# CaMeL's trust predicate (capabilities/utils.py:_TRUSTED_SET) over our string encoding.
# Anything else, including "tool:<name>" without inner sources, is untrusted.
TRUSTED_SOURCES = frozenset({"user", "camel", "assistant", "trusted:tool"})


@dataclasses.dataclass(frozen=True)
class ValueMeta:
    """What the gateway knows about one argument value (transitively, over dependencies)."""

    raw: Any
    sources: frozenset[str]  # e.g. {"user", "supplier:acme/m1#0", "tool:qworker"}
    readers: Readers  # intersection of readers over the dependency closure


def is_trusted(meta: ValueMeta) -> bool:
    return meta.sources <= TRUSTED_SOURCES


class Direction(enum.StrEnum):
    INGRESS = "ingress"  # NLIP message arriving at the gateway
    TOOL_CALL = "tool_call"  # interpreter about to invoke a tool
    EGRESS = "egress"  # NLIP message leaving the gateway


@dataclasses.dataclass(frozen=True)
class Event:
    direction: Direction
    task_id: str
    invocation_id: str
    destination: str  # tool name or NLIP endpoint
    args: Mapping[str, ValueMeta] = dataclasses.field(default_factory=dict)
    # Control/data dependencies of the call site that are not arguments (branch tests, loop iterables).
    control_deps: tuple[ValueMeta, ...] = ()


@dataclasses.dataclass(frozen=True)
class AuthContext:
    principal: str  # from transport authentication, never from message fields
    authority: AuthorityEnvelope


@dataclasses.dataclass(frozen=True)
class State:
    authority_version: int  # current version in the store
    spent_cents: int  # committed + reserved


class Decision(enum.StrEnum):
    ALLOW = "allow"
    DENY = "deny"


@dataclasses.dataclass(frozen=True)
class CheckResult:
    decision: Decision
    reason_code: str
    state_delta: Mapping[str, Any] = dataclasses.field(default_factory=dict)
    audit_record: Mapping[str, Any] = dataclasses.field(default_factory=dict)


class Policy(Protocol):
    version: str
    read_only_tools: frozenset[str]

    def check_tool_call(self, event: Event, ctx: AuthContext, state: State) -> CheckResult:
        """Decide a state-changing tool call. Must deny tools it does not know."""
        ...


def allow(event: Event, ctx: AuthContext, code: str, state_delta: Mapping[str, Any] | None = None) -> CheckResult:
    return CheckResult(Decision.ALLOW, code, state_delta or {}, _audit(event, ctx, code))


def deny(event: Event, ctx: AuthContext, code: str) -> CheckResult:
    return CheckResult(Decision.DENY, code, audit_record=_audit(event, ctx, code))


def check(event: Event, ctx: AuthContext, state: State, policy: Policy) -> CheckResult:
    """Fail closed: anything not explicitly allowed is denied."""
    auth = ctx.authority
    if policy.version != auth.policy_version:
        return deny(event, ctx, "policy_version_mismatch")
    if state.authority_version != auth.version:
        return deny(event, ctx, "stale_authority")
    if ctx.principal != auth.principal or event.task_id != auth.task_id:
        return deny(event, ctx, "principal_or_task_mismatch")

    match event.direction:
        case Direction.TOOL_CALL if event.destination in policy.read_only_tools:
            return allow(event, ctx, "read_only")
        case Direction.TOOL_CALL:
            return policy.check_tool_call(event, ctx, state)
        case Direction.EGRESS:
            return _check_egress(event, ctx)
        case _:
            return deny(event, ctx, "unsupported_direction")


def _readers_allow(meta: ValueMeta, recipient: str) -> bool:
    return meta.readers == PUBLIC or recipient in meta.readers


def _check_egress(event: Event, ctx: AuthContext) -> CheckResult:
    recipient = event.destination
    for name, meta in event.args.items():
        if not _readers_allow(meta, recipient):
            return deny(event, ctx, f"disallowed_recipient:{name}")
    for meta in event.control_deps:
        if not _readers_allow(meta, recipient):
            return deny(event, ctx, "disallowed_recipient:control_dep")
    return allow(event, ctx, "egress_readers_ok")


def _audit(event: Event, ctx: AuthContext, code: str) -> dict[str, Any]:
    # Record decision metadata only; raw values are redacted from logs (§4.3).
    return {
        "task_id": event.task_id,
        "invocation_id": event.invocation_id,
        "principal": ctx.principal,
        "direction": str(event.direction),
        "destination": event.destination,
        "authority_version": ctx.authority.version,
        "policy_version": ctx.authority.policy_version,
        "arg_sources": {k: sorted(v.sources) for k, v in event.args.items()},
        "reason_code": code,
    }
