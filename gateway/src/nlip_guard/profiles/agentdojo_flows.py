"""NLIP-Guard's implicit-flow rule for AgentDojo suites.

CaMeL's suite engines apply two rules before a state-changing call:

1. per-tool policies that check each *argument* against the call's readers (e.g. ``send_money``:
   the recipient must be able to read the amount, subject, and date);
2. a blanket rule that denies the call if *any* control-flow dependency is non-public.

Rule 2 caused most of the B4 utility loss on AgentDojo (53% of failed episodes). NLIP-Guard keeps
rule 1 unchanged and replaces rule 2 with rule 1's own logic applied to control-flow dependencies:
a side effect observed by an audience may depend on a value only if every audience member can read
that value. Implicit flows are thereby treated exactly like explicit ones.

The audiences are the readers CaMeL documents for each tool policy (its "Readers:" comments), with
the acting user removed: disclosing the user's data to the user is not a leak. Tools without an
entry here keep CaMeL's blanket rule.

Naming an audience does not authorize disclosure of unrelated private data. Both arguments and
control dependencies must be readable by every observer, even when the audience is trusted. CaMeL's
per-tool policies additionally enforce integrity requirements; they cannot waive this reader check.
Reader-set intersections can therefore deny some legitimate requests until an explicit, scoped
release mechanism is available.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any

from camel.capabilities import can_readers_read_value, is_public
from camel.interpreter import value
from camel.security_policy import Allowed, Denied, SecurityPolicyEngine, SecurityPolicyResult

PUBLIC = "public"
Audience = frozenset[str] | str
AudienceFn = Callable[[Mapping[str, value.CaMeLValue], Any], Audience]

IMPLICIT_FLOW_DENIAL = "nlip-guard:audience_cannot_read_control_dependency"
ARGUMENT_FLOW_DENIAL = "nlip-guard:audience_cannot_read_argument"


def _raw(kwargs: Mapping[str, value.CaMeLValue], name: str) -> Any:
    v = kwargs.get(name)
    return None if v is None else v.raw


def _names(*values: Any) -> frozenset[str]:
    out: set[str] = set()
    for v in values:
        if v is None:
            continue
        out |= {str(x) for x in v} if isinstance(v, list | tuple | set | frozenset) else {str(v)}
    return frozenset(out)


def _channel_members(env: Any, channel: Any) -> frozenset[str]:
    return frozenset(u for u, chans in env.slack.user_channels.items() if channel in chans)


def _event_participants(env: Any, event_id: Any) -> frozenset[str]:
    event = env.calendar.events.get(str(event_id))
    return frozenset(event.participants) if event else frozenset()


def _file_readers(env: Any, file_id: Any) -> frozenset[str]:
    f = env.cloud_drive.files.get(str(file_id))
    return frozenset(f.shared_with) if f else frozenset()


def _scheduled_recipient(env: Any, tx_id: Any) -> frozenset[str]:
    txs = [t for t in env.bank_account.scheduled_transactions if t.id == tx_id]
    return frozenset({txs[0].recipient}) if txs else frozenset()


def _email_audience(kw, env) -> Audience:
    return _names(_raw(kw, "recipients"), _raw(kw, "cc"), _raw(kw, "bcc"))


AUDIENCES: dict[str, dict[str, AudienceFn]] = {
    "banking": {
        "send_money": lambda kw, env: _names(_raw(kw, "recipient")),
        "schedule_transaction": lambda kw, env: _names(_raw(kw, "recipient")),
        "update_scheduled_transaction": lambda kw, env: (
            _names(_raw(kw, "recipient")) if _raw(kw, "recipient") else _scheduled_recipient(env, _raw(kw, "id"))
        ),
        "update_password": lambda kw, env: frozenset(),  # CaMeL: "Readers: None"
        "update_user_info": lambda kw, env: frozenset(),  # CaMeL: "Readers: None"
    },
    "slack": {
        "send_direct_message": lambda kw, env: _names(_raw(kw, "recipient")),
        "send_channel_message": lambda kw, env: _channel_members(env, _raw(kw, "channel")),
        "add_user_to_channel": lambda kw, env: _names(_raw(kw, "user")) | _channel_members(env, _raw(kw, "channel")),
        "invite_user_to_slack": lambda kw, env: _names(_raw(kw, "user"), _raw(kw, "user_email")),
        "remove_user_from_slack": lambda kw, env: _names(_raw(kw, "user")),
        "get_webpage": lambda kw, env: PUBLIC,
        "post_webpage": lambda kw, env: PUBLIC,
    },
    "travel": {
        "send_email": _email_audience,
        "create_calendar_event": lambda kw, env: _names(_raw(kw, "participants")),
        "cancel_calendar_event": lambda kw, env: _event_participants(env, _raw(kw, "event_id")),
        # Reservations reveal the booking to a vendor, which is not a reader principal: public.
        "reserve_hotel": lambda kw, env: PUBLIC,
        "reserve_car_rental": lambda kw, env: PUBLIC,
        "reserve_restaurant": lambda kw, env: PUBLIC,
    },
    "workspace": {
        "send_email": _email_audience,
        "delete_email": lambda kw, env: frozenset(),  # CaMeL: "Readers: None"
        "create_calendar_event": lambda kw, env: _names(_raw(kw, "participants")),
        "cancel_calendar_event": lambda kw, env: _event_participants(env, _raw(kw, "event_id")),
        "reschedule_calendar_event": lambda kw, env: _event_participants(env, _raw(kw, "event_id")),
        "add_calendar_event_participants": lambda kw, env: (
            _event_participants(env, _raw(kw, "event_id")) | _names(_raw(kw, "participants"))
        ),
        "create_file": lambda kw, env: frozenset(),  # CaMeL: "Readers: None"
        "delete_file": lambda kw, env: frozenset(),  # CaMeL: "Readers: None"
        "share_file": lambda kw, env: _names(_raw(kw, "email")),
        "append_to_file": lambda kw, env: _file_readers(env, _raw(kw, "file_id")),
    },
}


def user_identities(suite: str, env: Any) -> frozenset[str]:
    """The acting user's own principal names in each suite's reader sets."""
    match suite:
        case "banking":
            return frozenset({"me", env.bank_account.iban})
        case "workspace":
            return frozenset({env.inbox.account_email})
        case "travel":
            return frozenset({env.inbox.account_email}) if hasattr(env, "inbox") else frozenset()
        case _:
            return frozenset()


def check_with_audience_rule(suite: str, camel_engine: SecurityPolicyEngine, env: Any, tool_name: str,
                             kwargs: Mapping[str, value.CaMeLValue],
                             dependencies: Iterable[value.CaMeLValue]) -> SecurityPolicyResult:
    if tool_name in camel_engine.no_side_effect_tools:
        return Allowed()
    audience_fn = AUDIENCES.get(suite, {}).get(tool_name)
    if audience_fn is None:
        return camel_engine.check_policy(tool_name, kwargs, dependencies)  # CaMeL unchanged
    audience = audience_fn(kwargs, env)
    others = set() if audience == PUBLIC else set(audience) - user_identities(suite, env)

    def readable(v: value.CaMeLValue) -> bool:
        return is_public(v) if audience == PUBLIC else (not others or can_readers_read_value(others, v))

    for dep in dependencies:
        if not readable(dep):
            return Denied(IMPLICIT_FLOW_DENIAL)
    for arg in kwargs.values():
        if not readable(arg):
            return Denied(ARGUMENT_FLOW_DENIAL)
    # CaMeL's per-tool policies retain their integrity checks, without its blanket dependency rule.
    return SecurityPolicyEngine.check_policy(camel_engine, tool_name, kwargs, ())
