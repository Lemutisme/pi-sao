import pytest

from nlip_guard.authority import AuthorityEnvelope
from nlip_guard.store import HandleError, Store


@pytest.fixture
def store():
    return Store(":memory:")


def test_planner_token_resolves_to_its_task_only(store):
    task, token = store.create_task(principal="alice", profile="procurement", mode="b4", ablation="none")
    assert store.task_by_planner_token(token) == task
    assert store.task_by_planner_token(token + "x") is None
    row = store.db.execute("SELECT planner_token_sha256 FROM task").fetchone()
    assert token not in row[0]


def test_authority_versions(store):
    base = dict(principal="alice", task_id="t1", policy_version="procurement-v1")
    store.put_authority(AuthorityEnvelope(**base, constraints={"budget_cents": 100}))
    store.put_authority(AuthorityEnvelope(**base, version=2, constraints={"budget_cents": 200}))
    assert store.current_authority("t1").constraints["budget_cents"] == 200


def test_budget_reservation_is_cumulative_and_idempotent(store):
    assert store.reserve("t1", "k1", 60, 100)
    assert store.reserve("t1", "k1", 60, 100)  # same key: no double charge
    assert not store.reserve("t1", "k2", 60, 100)
    assert store.spent_cents("t1") == 60


def test_handles_are_scoped_and_single_use(store):
    h = store.register_handle(principal="alice", task_id="t1", value="x", sources={"supplier:acme/m1#0"},
                              readers="public", policy_version="procurement-v0")
    with pytest.raises(HandleError, match="handle_scope_mismatch"):
        store.resolve_handle(h, principal="mallory", task_id="t1")
    store.resolve_handle(h, principal="alice", task_id="t1", consume=True)
    with pytest.raises(HandleError, match="handle_replayed"):
        store.resolve_handle(h, principal="alice", task_id="t1", consume=True)
