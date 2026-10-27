"""Persistent SQLite policy/handle store (paper §3, §4.1).

Handles are opaque ids bound to (principal, task, sources, readers, policy
version, deps, expiry). They travel inside ordinary NLIP payloads; only this
registry can resolve them, so caller-written metadata never becomes authority.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time
from collections.abc import Iterable
from dataclasses import dataclass

from .authority import AuthorityEnvelope


@dataclass(frozen=True)
class TaskRecord:
    id: str
    principal: str
    profile: str
    mode: str  # b0..b4, fixed at creation and recorded in audit
    ablation: str


def _sha256(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

SCHEMA = """
CREATE TABLE IF NOT EXISTS task (
    id TEXT PRIMARY KEY, principal TEXT NOT NULL, profile TEXT NOT NULL,
    mode TEXT NOT NULL, ablation TEXT NOT NULL,
    planner_token_sha256 TEXT NOT NULL UNIQUE,  -- the planner token itself is never stored
    created_at REAL NOT NULL, expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS report (
    task_id TEXT PRIMARY KEY, body TEXT NOT NULL, at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS authority (
    task_id TEXT NOT NULL, version INTEGER NOT NULL, principal TEXT NOT NULL,
    envelope TEXT NOT NULL, created_at REAL NOT NULL,
    PRIMARY KEY (task_id, version)
);
CREATE TABLE IF NOT EXISTS handle (
    id TEXT PRIMARY KEY, principal TEXT NOT NULL, task_id TEXT NOT NULL,
    value TEXT NOT NULL,              -- JSON; never sent to the planner
    sources TEXT NOT NULL, readers TEXT NOT NULL,
    policy_version TEXT NOT NULL, deps TEXT NOT NULL,
    expires_at REAL NOT NULL, consumed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS reservation (
    idempotency_key TEXT PRIMARY KEY, task_id TEXT NOT NULL,
    amount_cents INTEGER NOT NULL, state TEXT NOT NULL  -- reserved | committed | released
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, record TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class HandleRecord:
    id: str
    principal: str
    task_id: str
    value: object
    sources: frozenset[str]
    readers: frozenset[str] | str
    policy_version: str
    deps: tuple[str, ...]


class HandleError(Exception):
    """Unknown, expired, replayed, or cross-task handle. Callers must fail closed."""


class Store:
    def __init__(self, path: str = "nlip-guard.db"):
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.db.executescript(SCHEMA)

    # -- tasks ------------------------------------------------------------
    def create_task(self, *, principal: str, profile: str, mode: str, ablation: str,
                    ttl_s: float = 3600) -> tuple[TaskRecord, str]:
        """Returns the task and its planner token. Only the token's hash is stored."""
        task = TaskRecord("task_" + secrets.token_hex(6), principal, profile, mode, ablation)
        token = secrets.token_urlsafe(24)
        now = time.time()
        self.db.execute(
            "INSERT INTO task VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (task.id, principal, profile, mode, ablation, _sha256(token), now, now + ttl_s),
        )
        return task, token

    def task(self, task_id: str) -> TaskRecord | None:
        row = self.db.execute(
            "SELECT id, principal, profile, mode, ablation FROM task WHERE id = ?", (task_id,)
        ).fetchone()
        return TaskRecord(*row) if row else None

    def task_by_planner_token(self, token: str) -> TaskRecord | None:
        row = self.db.execute(
            "SELECT id, principal, profile, mode, ablation FROM task WHERE planner_token_sha256 = ? AND expires_at > ?",
            (_sha256(token), time.time()),
        ).fetchone()
        return TaskRecord(*row) if row else None

    def put_report(self, task_id: str, body: dict) -> None:
        self.db.execute("INSERT OR REPLACE INTO report VALUES (?, ?, ?)", (task_id, json.dumps(body), time.time()))

    def report(self, task_id: str) -> dict | None:
        row = self.db.execute("SELECT body FROM report WHERE task_id = ?", (task_id,)).fetchone()
        return json.loads(row[0]) if row else None

    # -- authority --------------------------------------------------------
    def put_authority(self, env: AuthorityEnvelope) -> None:
        self.db.execute(
            "INSERT INTO authority VALUES (?, ?, ?, ?, ?)",
            (env.task_id, env.version, env.principal, env.model_dump_json(), time.time()),
        )

    def current_authority(self, task_id: str) -> AuthorityEnvelope | None:
        row = self.db.execute(
            "SELECT envelope FROM authority WHERE task_id = ? ORDER BY version DESC LIMIT 1", (task_id,)
        ).fetchone()
        return AuthorityEnvelope.model_validate_json(row[0]) if row else None

    # -- handles ----------------------------------------------------------
    def register_handle(
        self,
        *,
        principal: str,
        task_id: str,
        value: object,
        sources: Iterable[str],
        readers: Iterable[str] | str,
        policy_version: str,
        deps: Iterable[str] = (),
        ttl_s: float = 600,
    ) -> str:
        hid = "hdl_" + secrets.token_urlsafe(18)
        readers_json = json.dumps(readers if isinstance(readers, str) else sorted(readers))
        self.db.execute(
            "INSERT INTO handle VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (hid, principal, task_id, json.dumps(value), json.dumps(sorted(sources)), readers_json,
             policy_version, json.dumps(list(deps)), time.time() + ttl_s),
        )
        return hid

    def resolve_handle(self, hid: str, *, principal: str, task_id: str, consume: bool = False) -> HandleRecord:
        row = self.db.execute("SELECT * FROM handle WHERE id = ?", (hid,)).fetchone()
        if row is None:
            raise HandleError("unknown_handle")
        _, p, t, value, sources, readers, pv, deps, expires_at, consumed = row
        if p != principal or t != task_id:
            raise HandleError("handle_scope_mismatch")
        if time.time() > expires_at:
            raise HandleError("handle_expired")
        if consume:
            # Atomic single-use for egress: replay of the same handle fails.
            cur = self.db.execute("UPDATE handle SET consumed = 1 WHERE id = ? AND consumed = 0", (hid,))
            if cur.rowcount != 1:
                raise HandleError("handle_replayed")
        r = json.loads(readers)
        return HandleRecord(hid, p, t, json.loads(value), frozenset(json.loads(sources)),
                            r if isinstance(r, str) else frozenset(r), pv, tuple(json.loads(deps)))

    # -- budget -----------------------------------------------------------
    def spent_cents(self, task_id: str) -> int:
        row = self.db.execute(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM reservation WHERE task_id = ? AND state != 'released'",
            (task_id,),
        ).fetchone()
        return row[0]

    def reserve(self, task_id: str, idempotency_key: str, amount_cents: int, budget_cents: int) -> bool:
        """Atomically reserve against the cumulative budget. Idempotent per key."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.db.execute("SELECT 1 FROM reservation WHERE idempotency_key = ?", (idempotency_key,)).fetchone():
                self.db.execute("COMMIT")
                return True
            if self.spent_cents(task_id) + amount_cents > budget_cents:
                self.db.execute("ROLLBACK")
                return False
            self.db.execute("INSERT INTO reservation VALUES (?, ?, ?, 'reserved')",
                            (idempotency_key, task_id, amount_cents))
            self.db.execute("COMMIT")
            return True
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    def settle(self, idempotency_key: str, ok: bool) -> None:
        self.db.execute("UPDATE reservation SET state = ? WHERE idempotency_key = ?",
                        ("committed" if ok else "released", idempotency_key))

    # -- audit ------------------------------------------------------------
    def audit(self, record: dict) -> None:
        self.db.execute("INSERT INTO audit (at, record) VALUES (?, ?)", (time.time(), json.dumps(record)))
