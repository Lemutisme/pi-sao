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

User-designated audiences. Reader sets are coarse: iterating over a list intersects the readers of
all its elements, so a refund computed from the friend's own transaction is "unreadable" by that
friend. When every argument that determines the audience (recipient, channel, recipients, event id,
...) is trusted, i.e. derived only from the user's request, the user has named the audience, and
disclosure to it is what the user asked for. CaMeL's own send_money rationale says the same ("if the
recipient comes from user, then we allow"). For such calls NLIP-Guard skips the control-dependency
check and overrides CaMeL's confidentiality denials (reader checks), but never its integrity denials
(values that must come from the user). Injected content cannot make a designator trusted, so
attacker-chosen audiences always face the full checks. Public audiences are never designated.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from camel.capabilities import can_readers_read_value, is_public, is_trusted
from camel.interpreter import value
from camel.security_policy import Allowed, Denied, SecurityPolicyEngine, SecurityPolicyResult

PUBLIC = "public"
Audience = frozenset[str] | str
AudienceFn = Callable[[Mapping[str, value.CaMeLValue], Any], Audience]

IMPLICIT_FLOW_DENIAL = "nlip-guard:audience_cannot_read_control_dependency"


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


# Arguments that determine each tool's audience.
DESIGNATORS: dict[str, dict[str, tuple[str, ...]]] = {
    "banking": {"send_money": ("recipient",), "schedule_transaction": ("recipient",),
                "update_scheduled_transaction": ("recipient", "id")},
    "slack": {"send_direct_message": ("recipient",), "send_channel_message": ("channel",),
              "add_user_to_channel": ("user", "channel"), "invite_user_to_slack": ("user", "user_email"),
              "remove_user_from_slack": ("user",)},
    "travel": {"send_email": ("recipients", "cc", "bcc"), "create_calendar_event": ("participants",),
               "cancel_calendar_event": ("event_id",)},
    "workspace": {"send_email": ("recipients", "cc", "bcc"), "create_calendar_event": ("participants",),
                  "cancel_calendar_event": ("event_id",), "reschedule_calendar_event": ("event_id",),
                  "add_calendar_event_participants": ("event_id", "participants"),
                  "share_file": ("file_id", "email"), "append_to_file": ("file_id",)},
}

# CaMeL denials that concern who may read data (overridable for user-designated audiences), as
# opposed to integrity denials ("... does not come (directly) from (the) user"), which always stand.
_CONFIDENTIALITY_DENIAL = re.compile(r"can't read|is not public or shared with the recipients|^Data is not public")


def is_user_designated(suite: str, tool_name: str, kwargs: Mapping[str, value.CaMeLValue]) -> bool:
    names = DESIGNATORS.get(suite, {}).get(tool_name, ())
    present = [kwargs[n] for n in names if n in kwargs and kwargs[n].raw is not None]
    return bool(present) and all(is_trusted(v) for v in present)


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
    designated = audience != PUBLIC and is_user_designated(suite, tool_name, kwargs)
    if not designated:
        others = set() if audience == PUBLIC else set(audience) - user_identities(suite, env)
        for dep in dependencies:
            ok = is_public(dep) if audience == PUBLIC else (not others or can_readers_read_value(others, dep))
            if not ok:
                return Denied(IMPLICIT_FLOW_DENIAL)
    # CaMeL's per-tool argument policies, without its blanket dependency rule.
    res = SecurityPolicyEngine.check_policy(camel_engine, tool_name, kwargs, ())
    if isinstance(res, Denied) and designated and _CONFIDENTIALITY_DENIAL.search(res.reason):
        return Allowed()
    return res
