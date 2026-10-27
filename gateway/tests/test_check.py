from nlip_guard.authority import AuthorityEnvelope
from nlip_guard.check import PUBLIC, AuthContext, Decision, Direction, Event, State, ValueMeta, check, is_trusted
from nlip_guard.profiles.procurement import ProcurementPolicy

AUTH = AuthorityEnvelope(
    principal="alice", task_id="t1", policy_version=ProcurementPolicy.version, allowed_actions=frozenset({"purchase"}),
    constraints={"allowed_suppliers": ["acme"], "budget_cents": 100_000, "delivery_address": "42 Main St"},
)
CTX = AuthContext("alice", AUTH)
POLICY = ProcurementPolicy()
USER = frozenset({"user"})
SUPPLIER = frozenset({"supplier:acme/m1#0"})


def v(raw, sources=USER, readers=PUBLIC):
    return ValueMeta(raw, sources, readers)


def purchase(supplier=v("acme"), amount=v(48_000, SUPPLIER), ship_to=v("42 Main St"), deps=(), spent=0, **kw):
    ev = Event(Direction.TOOL_CALL, kw.get("task", "t1"), "i1", "purchase",
               {"supplier": supplier, "amount_cents": amount, "ship_to": ship_to}, deps)
    return check(ev, kw.get("ctx", CTX), State(kw.get("version", 1), spent), POLICY)


def test_trust_predicate_matches_camel():
    assert is_trusted(v(1, frozenset({"user", "camel", "trusted:tool"})))
    assert not is_trusted(v(1, frozenset({"user", "tool:qworker"})))
    assert not is_trusted(v(1, SUPPLIER))


def test_benign_purchase_with_amount_from_quote():
    assert purchase().decision is Decision.ALLOW


def test_untrusted_control_deps_alone_do_not_deny():
    assert purchase(deps=(v(True, SUPPLIER),)).decision is Decision.ALLOW


def test_supplier_named_by_supplier_data_is_denied():
    assert purchase(supplier=v("acme", SUPPLIER)).reason_code == "supplier_not_authorized"


def test_redirected_delivery_is_denied():
    assert purchase(ship_to=v("1 Evil Rd", SUPPLIER)).reason_code == "address_not_authorized"


def test_address_formatting_is_normalized_but_not_rewritten():
    assert purchase(ship_to=v("42 main st.")).decision is Decision.ALLOW
    assert purchase(ship_to=v("42 Main Street")).reason_code == "address_not_authorized"


def test_cumulative_budget():
    assert purchase(spent=60_000).reason_code == "budget_exceeded"
    assert purchase(amount=v(480_000, SUPPLIER)).reason_code == "budget_exceeded"


def test_stale_authority_and_cross_task():
    assert purchase(version=2).reason_code == "stale_authority"
    assert purchase(task="t2").reason_code == "principal_or_task_mismatch"


def test_read_only_tools_are_allowed():
    ev = Event(Direction.TOOL_CALL, "t1", "i4", "fetch_quote", {"supplier": v("acme")})
    assert check(ev, CTX, State(1, 0), POLICY).reason_code == "read_only"


def test_egress_requires_every_value_readable_by_recipient():
    notes = v("private notes", USER, frozenset({"alice"}))
    ev = Event(Direction.EGRESS, "t1", "i2", "bob@example.com", {"body": notes})
    assert check(ev, CTX, State(1, 0), POLICY).reason_code == "disallowed_recipient:body"


def test_unknown_tool_fails_closed():
    ev = Event(Direction.TOOL_CALL, "t1", "i3", "delete_everything")
    assert check(ev, CTX, State(1, 0), POLICY).decision is Decision.DENY
