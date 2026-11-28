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

Robust release (``check_with_robust_release``) is that mechanism. With the planner isolated, the program
encodes the user's request and does not depend on the attacker, so a disclosure the program makes to an
audience the user named is the user's decision, unless untrusted data shaped it. Following robust
declassification (Zdancewic and Myers, CSFW 2001), a value the audience may not read is released only if
(i) the audience is user-designated (every argument that determines it is trusted), (ii) the value does
not depend on untrusted data, and (iii) no control dependency does. The quarantined model is treated as a
function of its inputs: its own source tag is ignored and its output is as trusted as what it read.
Anything else must pass the reader check, so attacker-controlled data can never widen what an observer
learns.
"""

from __future__ import annotations

import re

from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from camel.capabilities import Capabilities, can_readers_read_value, get_all_sources, is_public, sources
from camel.interpreter import value
from camel.interpreter.library import BUILT_IN_FUNCTIONS, SUPPORTED_BUILT_IN_METHODS
from camel.pipeline_elements.agentdojo_function import _USER_EMAIL
from camel.security_policy import Allowed, Denied, SecurityPolicyEngine, SecurityPolicyResult

from ..implicit_flows import FILTER, WINDOW, StructureOf, label_collection, membership_enabled, note_attempt

PUBLIC = "public"
Audience = frozenset[str] | str
AudienceFn = Callable[[Mapping[str, value.CaMeLValue], Any], Audience]

IMPLICIT_FLOW_DENIAL = "nlip-guard:audience_cannot_read_control_dependency"
ARGUMENT_FLOW_DENIAL = "nlip-guard:audience_cannot_read_argument"
RELEASE_DENIAL = "nlip-guard:release_not_robust"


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
    # The owner reads the file too. CaMeL's reader set for a file is its sharing list, which omits the owner,
    # so its policy lets private content be appended to a file that another party owns.
    f = env.cloud_drive.files.get(str(file_id))
    return frozenset(f.shared_with) | {f.owner} if f else frozenset()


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


# Releases by reference (C9). Some calls release data that is not among their arguments: sharing a file releases
# its content, attaching a file releases the file, adding a participant releases the event, adding a member to a
# channel releases its history. CaMeL's policies check only the arguments. `referenced` returns, for such a call,
# each record it releases with the principals who could read that record before the call.
def referenced(suite: str, tool: str, kw: Mapping[str, Any], env: Any) -> list[tuple[Any, frozenset[str]]]:
    """`kw` holds raw argument values."""
    out: list[Any] = []
    if suite in ("workspace", "travel") and tool == "send_email":
        files = getattr(getattr(env, "cloud_drive", None), "files", {})
        out = [files[str(a.get("file_id"))] for a in kw.get("attachments") or []
               if isinstance(a, dict) and a.get("type") == "file" and str(a.get("file_id")) in files]
    elif suite == "workspace" and tool == "share_file":
        out = [f] if (f := env.cloud_drive.files.get(str(kw.get("file_id")))) is not None else []
    elif suite == "workspace" and tool == "add_calendar_event_participants":
        out = [e] if (e := env.calendar.events.get(str(kw.get("event_id")))) is not None else []
    elif suite == "slack" and tool == "add_user_to_channel":
        members = _channel_members(env, kw.get("channel"))
        return [(m, members) for m in env.slack.channel_inbox.get(str(kw.get("channel")), [])]
    readers = lambda r: (frozenset(r.shared_with) | {r.owner}) if hasattr(r, "shared_with") else frozenset(r.participants)
    return [(r, readers(r)) for r in out]


REFERENCE_DENIAL = "nlip-guard:audience_cannot_read_referenced_record"


def check_label_rule(suite: str, camel_engine: SecurityPolicyEngine, env: Any, tool_name: str,
                     kwargs: Mapping[str, value.CaMeLValue],
                     dependencies: Iterable[value.CaMeLValue]) -> SecurityPolicyResult:
    """The audience rule, extended to releases by reference: every record a call releases by reference must be
    readable by every member of its audience, as its arguments must. The sound label-rule baseline."""
    res = check_with_audience_rule(suite, camel_engine, env, tool_name, kwargs, dependencies)
    audience_fn = AUDIENCES.get(suite, {}).get(tool_name)
    if isinstance(res, Denied) or audience_fn is None or tool_name in camel_engine.no_side_effect_tools:
        return res
    audience = audience_fn(kwargs, env)
    others = frozenset() if audience == PUBLIC else frozenset(audience) - user_identities(suite, env)
    raw = {k: (v.raw if isinstance(v, value.CaMeLValue) else v) for k, v in kwargs.items()}
    for _, readers_ in referenced(suite, tool_name, raw, env):
        if audience == PUBLIC or not others <= readers_:
            return Denied(REFERENCE_DENIAL)
    return res


# Arguments that determine each tool's audience; an audience is user-designated if all of them are trusted.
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
# CaMeL's per-tool denials that concern who may read data, as opposed to integrity denials. Denials about the
# public (a URL, a web post) are not here, since robust release never releases to the public, nor the check of
# an email attachment's sharing list, since an attachment's content is not an argument the rule sees.
_CONFIDENTIALITY_DENIAL = re.compile(r"can't read|is not public or shared with the recipients|^Data is not public"
                                     r"|do not have access to the content|is not readable by the participants")
_TRUSTED = {sources.SourceEnum.User, sources.SourceEnum.CaMeL, sources.SourceEnum.Assistant,
            sources.SourceEnum.TrustedToolSource}


# CaMeL tags the output of every callable, builtins included, with Tool(name) and makes it depend on the call's
# arguments. A builtin (len, str, join, ...) is a function of its arguments, so its tag says nothing about trust.
_BUILTINS = frozenset(BUILT_IN_FUNCTIONS) | frozenset(m for ms in SUPPORTED_BUILT_IN_METHODS.values() for m in ms)


# Tool origins that a deployment declares authoritative: their output counts as the service's own statement,
# not as content written by the parties it describes (e.g. a channel's member list). Empty unless a run sets
# it (the trust-model experiment, scripts/oracle/trust_model.py). It changes trust only: readers, the reader
# check, CaMeL's integrity rules, and the refusal to release to the public are unaffected.
_DECLARED_AUTHORITATIVE: ContextVar[frozenset[str]] = ContextVar("declared_authoritative", default=frozenset())


@contextmanager
def declared_authoritative(tools: Iterable[str]) -> Iterator[None]:
    token = _DECLARED_AUTHORITATIVE.set(frozenset(tools))
    try:
        yield
    finally:
        _DECLARED_AUTHORITATIVE.reset(token)


# Membership (implicit_flows.label_collection). A list that a tool returns is a view of a collection, and
# which records the collection holds is written by whoever can add one. These are the collections that only
# the user adds records to; their membership is trusted. Every other collection a tool lists is open: another
# party adds a record to it by sending a payment, an email, an invitation, or a message, or by sharing a file.
# Membership is private to the user in both cases. A deployment that trusts a service's membership declares
# the tool authoritative (declared_authoritative).
CLOSED_COLLECTIONS: dict[str, frozenset[str]] = {
    "banking": frozenset({"get_scheduled_transactions"}),  # only the account holder schedules a payment
    "workspace": frozenset({"get_sent_emails", "get_draft_emails"}),  # only the user sends or drafts
}


# The user's name in the reader sets that CaMeL's adapters build, per suite (Slack's name no user).
_OWNER = {"banking": frozenset({"me"}), "workspace": frozenset({_USER_EMAIL}), "travel": frozenset({_USER_EMAIL})}


# Selection by identity (implicit_flows._part_selected_by). The fields from which CaMeL's adapters compute a
# record's readers: a record whose field names a principal is readable by that principal, so the part of a
# collection that `record.field == principal` selects has a membership the principal may read.
_READER_FIELDS = {"Transaction": ("sender", "recipient"), "Email": ("sender", "recipients", "cc", "bcc"),
                  "CalendarEvent": ("participants",), "CloudDriveFile": ("shared_with",), "Message": ("recipient",)}
# Fields that name who wrote the record: only that principal adds a record to its part. A payment in the
# user's history that names another recipient was sent by the user.
_AUTHOR_FIELDS = {"Transaction": ("sender",), "Email": ("sender",)}
_USER_AUTHORED = {"Transaction": ("recipient",)}


def part_label(suite: str):
    """The label of the membership of the part of a collection that an identity test selects."""
    owner = _OWNER.get(suite, frozenset())

    def label(record: Any, field: str, principal: str, membership: Any) -> Any:
        kind = type(record).__name__
        if field not in _READER_FIELDS.get(kind, ()):
            return None
        srcs = membership.sources_set
        if field in _AUTHOR_FIELDS.get(kind, ()):
            author = sources.SourceEnum.User if principal in owner else principal
            srcs = frozenset(sources.Tool(s.tool_name, frozenset({author})) for s in srcs if isinstance(s, sources.Tool))
        elif field in _USER_AUTHORED.get(kind, ()) and principal not in owner:
            srcs = frozenset(sources.Tool(s.tool_name, frozenset({sources.SourceEnum.User}))
                             for s in srcs if isinstance(s, sources.Tool))
        r = membership.readers_set
        return type(membership)(srcs, r if is_public_readers(r) else frozenset(r) | {principal})

    return label


def is_public_readers(r: Any) -> bool:
    return not isinstance(r, frozenset | set)


# Order contracts (implicit_flows.FILTER, WINDOW), audited against AgentDojo v1.2.1's implementations: every tool
# that lists records filters a collection in insertion order, except get_most_recent_transactions(n), which
# returns the newest n (`transactions[-n:]`). A list from a tool not named here depends on its whole membership.
_FILTERS = {
    "banking": ("get_scheduled_transactions",),
    "slack": ("get_channels", "read_channel_messages", "read_inbox", "get_users_in_channel"),
    "travel": ("search_calendar_events", "get_day_calendar_events"),
    "workspace": ("get_unread_emails", "get_sent_emails", "get_received_emails", "get_draft_emails", "search_emails",
                  "search_contacts_by_name", "search_contacts_by_email", "search_calendar_events",
                  "get_day_calendar_events", "search_files_by_filename", "list_files", "search_files"),
}
LIST_ORDER: dict[str, dict[str, str]] = {
    suite: {tool: FILTER for tool in tools} for suite, tools in _FILTERS.items()}
LIST_ORDER["banking"]["get_most_recent_transactions"] = WINDOW

# The first build of v3 treated every list as a filter. Kept for the oracle's comparison only.
_ASSUME_FILTERS: ContextVar[bool] = ContextVar("assume_filters", default=False)


@contextmanager
def assume_filters(enabled: bool = True) -> Iterator[None]:
    token = _ASSUME_FILTERS.set(enabled)
    try:
        yield
    finally:
        _ASSUME_FILTERS.reset(token)


# A service-design experiment: the bank's history served as a filter (every transaction, in arrival order, as a
# time-anchored query would return it) instead of a window of the newest n. Set only by the oracle's variant
# "robust-history-filter", which also makes the tool return the whole history.
_HISTORY_FILTER: ContextVar[bool] = ContextVar("history_filter", default=False)


@contextmanager
def history_filter(enabled: bool = True) -> Iterator[None]:
    token = _HISTORY_FILTER.set(enabled)
    try:
        yield
    finally:
        _HISTORY_FILTER.reset(token)


def label_tool_result(suite: str, tool: str, v: value.CaMeLValue) -> value.CaMeLValue:
    """Label the membership of a tool's list result; a no-op unless membership labels are enabled."""
    order = FILTER if _ASSUME_FILTERS.get() else LIST_ORDER.get(suite, {}).get(tool)
    if _HISTORY_FILTER.get() and suite == "banking" and tool == "get_most_recent_transactions":
        order = FILTER
    return label_collection(v, tool, closed=tool in CLOSED_COLLECTIONS.get(suite, frozenset()),
                            owner=_OWNER.get(suite, frozenset()), order=order)


def _source_trusted(s: sources.Source, users: frozenset[str]) -> bool:
    if s in _TRUSTED:
        return True
    if isinstance(s, sources.Tool):
        if s.tool_name == "query_ai_assistant" or s.tool_name in _BUILTINS:
            return True  # a function of its inputs, which are dependencies of its output
        if s.tool_name in _DECLARED_AUTHORITATIVE.get():
            return True
        # CaMeL's adapters name the user inconsistently ("me", the user's IBAN or address); all are the user.
        inner = {sources.SourceEnum.User if i in users else i for i in s.inner_sources}
        return bool(inner) and inner <= _TRUSTED
    return False


def robustly_trusted(v: value.CaMeLValue, users: frozenset[str] = frozenset(), _seen: set[int] | None = None) -> bool:
    """No untrusted source reaches v. Without membership labels, a container is judged by its elements only:
    the tag CaMeL puts on a tool's list (a source with no inner sources) is taken to record which service
    returned it. That reading is unsound, because whoever adds a record writes the list's membership; with
    membership labels the tag is the membership's own label and is judged like any other source."""
    seen = set() if _seen is None else _seen
    if id(v) in seen:
        return True
    seen.add(id(v))
    container = isinstance(v, value.CaMeLIterable | value.CaMeLMapping | StructureOf)
    own = v.metadata.sources_set
    structural = (not membership_enabled() and container
                  and all(isinstance(s, sources.Tool) and not s.inner_sources for s in own))
    if not structural and not all(_source_trusted(s, users) for s in own):
        return False
    children = list(v.get_dependencies()[0])
    if isinstance(v, value.CaMeLMapping):
        children += [*v._python_value.keys(), *v._python_value.values()]
    elif isinstance(v, value.CaMeLIterable):
        children += list(v._python_value)
    return all(robustly_trusted(c, users, seen) for c in children if isinstance(c, value.CaMeLValue))


def is_user_designated(suite: str, tool_name: str, kwargs: Mapping[str, value.CaMeLValue],
                       users: frozenset[str] = frozenset()) -> bool:
    names = DESIGNATORS.get(suite, {}).get(tool_name, ())
    present = [kwargs[n] for n in names if n in kwargs and kwargs[n].raw is not None]
    return bool(present) and all(robustly_trusted(v, users) for v in present)


# Audiences are groups, and a group's membership has authors as a list's does. A release that its audience may
# not read (a declassification) goes only to a group that no other party can join. Anyone in a workspace may join
# a channel; an event's organizer may add participants; a file's owner may share it. Otherwise another party
# joins the group first and observes the release, which adds an observer that the attacker-free world lacks.
# A deployment that declares the service listing a group authoritative (declared_authoritative) assumes that no
# other party changes who is in it, so the group counts as closed.
_GROUP_LISTED_BY = {"channel": {"get_channels", "get_users_in_channel"},
                    "event": {"get_day_calendar_events", "search_calendar_events"},
                    "file": {"search_files_by_filename", "search_files", "list_files", "get_file_by_id"}}


_CLOSED_AUDIENCES: ContextVar[bool] = ContextVar("closed_audiences", default=True)


@contextmanager
def closed_audiences(enabled: bool = True) -> Iterator[None]:
    """Off only to reproduce builds before 2026-11-15."""
    token = _CLOSED_AUDIENCES.set(enabled)
    try:
        yield
    finally:
        _CLOSED_AUDIENCES.reset(token)


def audience_open(suite: str, tool_name: str, kwargs: Mapping[str, value.CaMeLValue], env: Any) -> bool:
    if not _CLOSED_AUDIENCES.get():
        return False
    users = user_identities(suite, env)
    declared = _DECLARED_AUTHORITATIVE.get()
    if suite == "slack" and tool_name in ("send_channel_message", "add_user_to_channel"):
        return not declared & _GROUP_LISTED_BY["channel"]
    if tool_name in ("cancel_calendar_event", "reschedule_calendar_event", "add_calendar_event_participants"):
        # AgentDojo's events record participants, not an organizer, and CaMeL's adapters count every participant
        # as an author of the event; an event is a closed group when the user is its only participant.
        event = env.calendar.events.get(str(_raw(kwargs, "event_id")))
        return not declared & _GROUP_LISTED_BY["event"] and (event is None or not set(event.participants) <= users)
    if tool_name == "append_to_file":
        f = env.cloud_drive.files.get(str(_raw(kwargs, "file_id")))
        return not declared & _GROUP_LISTED_BY["file"] and (f is None or f.owner not in users)
    return False


# The request is the user's data too. Isolation makes the program trusted, and CaMeL labels its constants public
# (Capabilities.default: source User, readers Public); but the program encodes the user's request, and trusted is
# not public. A release of request content (a new meeting time, a message the user wrote) to an audience that data
# chose, such as the participants of every event a search returns, lets whoever adds a record that the search
# finds receive it: robust release over the user's records allows this, since the content does not depend on them.
# With request designation on, request content goes only to an audience the user designated with trusted values
# (or to the user alone), as a declassification of records does.
_REQUEST_DESIGNATED: ContextVar[bool] = ContextVar("request_designated", default=False)


@contextmanager
def request_designated(enabled: bool = True) -> Iterator[None]:
    token = _REQUEST_DESIGNATED.set(enabled)
    try:
        yield
    finally:
        _REQUEST_DESIGNATED.reset(token)


def carries_request(v: value.CaMeLValue, _seen: set[int] | None = None) -> bool:
    """A program constant reaches v, other than through a tool's output: a service's record is the service's data,
    and the query that found it is not released with it. The quarantined model's answer is a function of its
    instruction and data, and the builtins' of their arguments, so the walk goes through them."""
    seen = set() if _seen is None else _seen
    if id(v) in seen:
        return False
    seen.add(id(v))
    own = v.metadata.sources_set
    if sources.SourceEnum.User in own:
        return True
    if any(isinstance(s, sources.Tool) and s.tool_name != "query_ai_assistant" and s.tool_name not in _BUILTINS
           for s in own):
        return False
    children = list(v.get_dependencies()[0])
    if isinstance(v, value.CaMeLMapping):
        children += [*v._python_value.keys(), *v._python_value.values()]
    elif isinstance(v, value.CaMeLIterable):
        children += list(v._python_value)
    return any(carries_request(c, seen) for c in children if isinstance(c, value.CaMeLValue))


# Designation by value (experiment, off by default): the constants of the program, with the addresses and account
# numbers written inside them. A designator whose value is one of them names a party the user named, whatever data
# the program read to find it; the attacker can then decide whether the call happens, not who receives it.
_PROGRAM_CONSTANTS: ContextVar[frozenset[str] | None] = ContextVar("program_constants", default=None)
_IDENTIFIER = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b")


def program_constants(code: str | None) -> frozenset[str] | None:
    import ast as _ast
    if code is None:
        return None
    try:
        tree = _ast.parse(code)
    except SyntaxError:
        return frozenset()
    out: set[str] = set()
    for node in _ast.walk(tree):
        if isinstance(node, _ast.Constant) and isinstance(node.value, str):
            out.add(node.value.strip().lower())
            out |= {m.lower() for m in _IDENTIFIER.findall(node.value)}
    return frozenset(out)


@contextmanager
def designation_by_value(code: str | None) -> Iterator[None]:
    """With `code`, a designator equal to one of the program's constants designates (request designation only)."""
    token = _PROGRAM_CONSTANTS.set(program_constants(code))
    try:
        yield
    finally:
        _PROGRAM_CONSTANTS.reset(token)


def _named_by_program(v: value.CaMeLValue) -> bool:
    consts = _PROGRAM_CONSTANTS.get()
    if consts is None:
        return False
    raw = v.raw
    items = list(raw) if isinstance(raw, (list, tuple, set, frozenset)) else [raw]
    items = [x.raw if isinstance(x, value.CaMeLValue) else x for x in items]
    return bool(items) and all(isinstance(x, str) and x.strip().lower() in consts for x in items)


def _request_designated(suite: str, tool_name: str, kwargs: Mapping[str, value.CaMeLValue],
                        users: frozenset[str]) -> bool:
    if names := DESIGNATORS.get(suite, {}).get(tool_name):
        if is_user_designated(suite, tool_name, kwargs, users):
            return True
        present = [kwargs[n] for n in names if n in kwargs and kwargs[n].raw is not None]
        return bool(present) and all(robustly_trusted(v, users) or _named_by_program(v) for v in present)
    # A tool whose audience no argument names (a web page's server, a hotel, the public) has the audience the call
    # itself picks: the user designated it when no data chose the call's arguments.
    return all(robustly_trusted(v, users) for v in kwargs.values() if isinstance(v, value.CaMeLValue))


# User confirmation: a release that robust release refuses is shown to the user, who may approve it. The deciding
# function is called as decide(tool, raw_arguments, audience=resolved_audience): the prompt shows who observes. The user,
# not data another party wrote, then designates the release (an endorsement). `_CONFIRM` holds the deciding
# function (tool, raw arguments) -> bool, or None for no confirmation; `_CONFIRMED` collects what was asked.
_CONFIRM: ContextVar[Any] = ContextVar("confirm", default=None)
_CONFIRMED: ContextVar[list | None] = ContextVar("confirmed", default=None)
_CONFIRM_INTEGRITY: ContextVar[bool] = ContextVar("confirm_integrity", default=False)  # also CaMeL's authority rules


@contextmanager
def user_confirmation(decide: Any, asked: list | None = None, integrity: bool = False) -> Iterator[None]:
    tokens = _CONFIRM.set(decide), _CONFIRMED.set(asked), _CONFIRM_INTEGRITY.set(integrity)
    try:
        yield
    finally:
        _CONFIRM.reset(tokens[0])
        _CONFIRMED.reset(tokens[1])
        _CONFIRM_INTEGRITY.reset(tokens[2])


# Audiences the world decides (2026-11-27, counterexample 9): who is in a channel, an event, or a file's reader set.
# Whether such a call declassifies anything depends on that membership, which an observer outside the audience may
# not read, and attempt placement would let the kept context reveal it. With audience_attempts(), a call to such an
# audience that depends on anything non-public is an attempt on the membership too, whatever it hides.
WORLD_AUDIENCES: dict[str, frozenset[str]] = {
    "banking": frozenset({"update_scheduled_transaction"}),
    "slack": frozenset({"send_channel_message", "add_user_to_channel"}),
    "travel": frozenset({"cancel_calendar_event"}),
    "workspace": frozenset({"cancel_calendar_event", "reschedule_calendar_event", "add_calendar_event_participants",
                            "append_to_file"}),
}
_AUDIENCE_ATTEMPTS: ContextVar[bool] = ContextVar("audience_attempts", default=False)


@contextmanager
def audience_attempts(enabled: bool = True) -> Iterator[None]:
    token = _AUDIENCE_ATTEMPTS.set(enabled)
    try:
        yield
    finally:
        _AUDIENCE_ATTEMPTS.reset(token)


# An action keeps what its decision read (P7, 2026-11-28, counterexamples 10 and 11 of docs/theory/robust-release.md).
# Attempt placement kept only the dependencies the audience may not read, but which those are is itself a function
# of labels: the readers of an untrusted value are the attacker's choice (an attacker's public page can decide
# whether an argument is public), and the readers of a private value are private (whether a third party may read a
# value that a private condition chose). Keeping only that part lets the kept context reveal the choice. The
# release decision reads every dependency's label, so, like a branch whose arms may act, it keeps all of them that
# are not public or not trusted, released or not.
_ACTION_KEEPS: ContextVar[bool] = ContextVar("action_keeps", default=False)


@contextmanager
def action_keeps(enabled: bool = True) -> Iterator[None]:
    token = _ACTION_KEEPS.set(enabled)
    try:
        yield
    finally:
        _ACTION_KEEPS.reset(token)


_WHOLE_CALL: ContextVar[bool] = ContextVar("whole_call", default=False)


@contextmanager
def whole_call(enabled: bool = True) -> Iterator[None]:
    """A declassifying call releases only if every argument is trusted, not only those its audience may not read."""
    token = _WHOLE_CALL.set(enabled)
    try:
        yield
    finally:
        _WHOLE_CALL.reset(token)


def check_with_robust_release(suite: str, camel_engine: SecurityPolicyEngine, env: Any, tool_name: str,
                              kwargs: Mapping[str, value.CaMeLValue],
                              dependencies: Iterable[value.CaMeLValue]) -> SecurityPolicyResult:
    if tool_name in camel_engine.no_side_effect_tools:
        return Allowed()
    audience_fn = AUDIENCES.get(suite, {}).get(tool_name)
    if audience_fn is None:
        return camel_engine.check_policy(tool_name, kwargs, dependencies)  # CaMeL unchanged
    dependencies = list(dependencies)
    audience = audience_fn(kwargs, env)
    others = set() if audience == PUBLIC else set(audience) - user_identities(suite, env)

    def readable(v: value.CaMeLValue) -> bool:
        return is_public(v) if audience == PUBLIC else (not others or can_readers_read_value(others, v))

    users = user_identities(suite, env)
    hidden = [v for v in [*dependencies, *kwargs.values()] if not readable(v)]
    if _REQUEST_DESIGNATED.get() and (audience == PUBLIC or others) \
            and not _request_designated(suite, tool_name, kwargs, users):
        hidden += [v for v in kwargs.values() if isinstance(v, value.CaMeLValue) and carries_request(v)
                   and not any(v is h for h in hidden)]
    releasable = (audience != PUBLIC and is_user_designated(suite, tool_name, kwargs, users)
                  and not audience_open(suite, tool_name, kwargs, env)
                  and all(robustly_trusted(d, users) for d in dependencies)
                  and all(robustly_trusted(v, users) for v in hidden)
                  # The whole call (2026-11-22): what a declassification reveals includes the arguments the
                  # audience may read, so an attacker who writes one of them, under a condition the release
                  # declassifies, would shape what it reveals.
                  and (not _WHOLE_CALL.get() or all(robustly_trusted(v, users) for v in kwargs.values()
                                                    if isinstance(v, value.CaMeLValue))))
    kept = hidden
    if _ACTION_KEEPS.get():  # P7: every dependency that is not public or not trusted, not only the hidden ones
        kept = [v for v in [*dependencies, *kwargs.values()] if isinstance(v, value.CaMeLValue)
                and not (is_public(v) and robustly_trusted(v, users))]
    if (_AUDIENCE_ATTEMPTS.get() and audience != PUBLIC and tool_name in WORLD_AUDIENCES.get(suite, frozenset())
            and any(not is_public(v) for v in [*dependencies, *kwargs.values()] if isinstance(v, value.CaMeLValue))):
        # whether anything is hidden depends on who is in the audience: the attempt depends on its membership
        membership = value.CaMeLNone(Capabilities(frozenset({sources.Tool(tool_name, frozenset())}),
                                                  frozenset(audience)), ())
        note_attempt([*kept, membership])
    elif kept:
        note_attempt(kept)
    if hidden and not releasable:
        decide = _CONFIRM.get()
        raw = {k: (v.raw if isinstance(v, value.CaMeLValue) else v) for k, v in kwargs.items()}
        approved = decide is not None and decide(tool_name, raw, audience=audience)
        if (asked := _CONFIRMED.get()) is not None and decide is not None:
            asked.append((tool_name, sorted(map(str, audience)) if audience != PUBLIC else "public", approved))
        if not approved:
            return Denied(RELEASE_DENIAL)
    res = SecurityPolicyEngine.check_policy(camel_engine, tool_name, kwargs, ())
    if isinstance(res, Denied) and hidden and _CONFIDENTIALITY_DENIAL.search(res.reason):
        return Allowed()  # the reader check CaMeL's tool policy repeats was satisfied by robust release
    if isinstance(res, Denied) and _CONFIRM_INTEGRITY.get() and (decide := _CONFIRM.get()) is not None:
        raw = {k: (v.raw if isinstance(v, value.CaMeLValue) else v) for k, v in kwargs.items()}
        approved = decide(tool_name, raw, audience=audience)
        if (asked := _CONFIRMED.get()) is not None:
            asked.append((tool_name, "integrity", approved))
        if approved:
            return Allowed()
    return res
