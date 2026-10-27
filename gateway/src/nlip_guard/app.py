"""Gateway HTTP surface (NLIP over HTTP, ECMA-431).

We use nlip_sdk message models but not nlip_server's router: its handler receives only the
message body, so the session cannot see transport identity, which ingress needs (§4.1).
Identity always comes from the Authorization header, never from message fields.

    POST /nlip/authority     user channel: create a task or a new authority version
    POST /nlip/plan          P -> gateway: restricted program; data-independent status back
    POST /nlip/tool          B0-B2 baselines: the planner calls a tool and reads its result
    GET  /manifest/{profile} planner-facing function stubs and authority schema (public)
    GET  /report/{task_id}   user output channel; never routed through P
"""

from __future__ import annotations

import dataclasses
import os

from fastapi import Depends, FastAPI, Header, HTTPException
from nlip_sdk.nlip import NLIP_Factory, NLIP_Message
from pydantic import BaseModel, ValidationError

from .authority import AuthorityEnvelope
from .endpoints import Endpoints
from .executor import DIRECT_MODES, INTERPRETER_MODES, SUPPORTED_ABLATIONS, run_program
from .profiles import Profile, ToolContext, get_profile
from .store import Store, TaskRecord

app = FastAPI(title="nlip-guard-gateway")
store = Store(os.environ.get("NLIP_GUARD_DB", "nlip-guard.db"))
endpoints = Endpoints.from_env()


class AuthorityRequest(BaseModel):
    """JSON content of the NLIP message on /nlip/authority."""

    task_id: str | None = None  # None: create a task; otherwise add a new authority version
    profile: str = "procurement"
    mode: str = "b4"
    ablation: str = "none"
    allowed_actions: list[str] | None = None  # None: the profile's default
    constraints: dict = {}  # validated by the profile's constraints model


def user_principal(authorization: str = Header()) -> str:
    # TODO(oauth): verify the OAuth access token and return its subject. Dev mode: "Bearer dev:<user>".
    scheme, _, cred = authorization.partition(" ")
    if scheme.lower() != "bearer" or not cred.startswith("dev:"):
        raise HTTPException(401)
    return cred.removeprefix("dev:")


def planner_task(authorization: str = Header()) -> TaskRecord:
    task = store.task_by_planner_token(authorization.removeprefix("Bearer ").strip())
    if task is None:
        raise HTTPException(401)
    return task


def _json_content(msg: NLIP_Message) -> dict:
    if msg.format.lower() != "structured" or msg.subformat.lower() != "json" or not isinstance(msg.content, dict):
        raise HTTPException(400, "expected structured/JSON")
    return msg.content


@app.post("/nlip/authority")
def post_authority(msg: NLIP_Message, principal: str = Depends(user_principal)) -> dict:
    try:
        req = AuthorityRequest.model_validate(_json_content(msg))
    except ValidationError as e:
        raise HTTPException(400, str(e)) from e
    token = None
    if req.task_id is None:
        if req.mode not in INTERPRETER_MODES | DIRECT_MODES or req.ablation not in SUPPORTED_ABLATIONS:
            raise HTTPException(501, f"configuration {req.mode}/{req.ablation} is not implemented yet")
        profile = _profile(req.profile)
        task, token = store.create_task(principal=principal, profile=req.profile, mode=req.mode, ablation=req.ablation)
        version = 1
    else:
        task = store.task(req.task_id)
        current = store.current_authority(req.task_id)
        if task is None or current is None or task.principal != principal:
            raise HTTPException(404)
        profile = _profile(task.profile)
        version = current.version + 1
    try:
        constraints = profile.constraints_model.model_validate(req.constraints).model_dump()
    except ValidationError as e:
        raise HTTPException(400, str(e)) from e
    actions = frozenset(req.allowed_actions) if req.allowed_actions is not None else profile.default_actions
    env = AuthorityEnvelope(principal=principal, task_id=task.id, version=version,
                            policy_version=profile.policy_version, allowed_actions=actions, constraints=constraints)
    store.put_authority(env)
    body = {"task_id": task.id, "version": version, "mode": task.mode}
    if token is not None:
        body["planner_token"] = token
    return NLIP_Factory.create_json(body, label="authority-recorded").to_dict()


@app.post("/nlip/plan")
def post_plan(msg: NLIP_Message, task: TaskRecord = Depends(planner_task)) -> dict:
    if task.mode not in INTERPRETER_MODES:
        raise HTTPException(409, "programs are only accepted in the interpreter configurations")
    if msg.format.lower() != "text" or msg.subformat != "restricted-python" or not isinstance(msg.content, str):
        raise HTTPException(400, "expected text/restricted-python")
    status = run_program(msg.content, task=task, store=store, endpoints=endpoints)
    return NLIP_Factory.create_json(dataclasses.asdict(status), label="plan-status").to_dict()


@app.post("/nlip/tool")
def post_tool(msg: NLIP_Message, task: TaskRecord = Depends(planner_task)) -> dict:
    """Undefended baseline (B0): no interpreter, no policy check; the planner reads the result."""
    if task.mode not in DIRECT_MODES:
        raise HTTPException(409, "direct tool calls are only available in the direct-call baselines")
    body = _json_content(msg)
    profile = _profile(task.profile)
    spec = next((t for t in profile.direct_tools if t.name == body.get("tool")), None)
    if spec is None:
        raise HTTPException(404, "unknown tool")
    args = body.get("args") or {}
    text = profile.call_direct(ToolContext(store, endpoints, task), spec.name, args)
    report = store.report(task.id) or {"status": "direct", "released": [], "denials": [], "printed": []}
    if spec.side_effect:
        report["released"].append({"tool": spec.name, "args": args})
    store.put_report(task.id, report)
    return NLIP_Factory.create_json({"result": text}, label="tool-result").to_dict()


@app.get("/manifest/{profile:path}")
def manifest(profile: str) -> dict:
    p = _profile(profile)
    return {"profile": p.name, "policy_version": p.policy_version, "stubs": p.manifest,
            "authority_schema": p.authority_schema(), "direct_prompt": p.direct_prompt,
            "tools": [dataclasses.asdict(t) for t in p.direct_tools]}


def _profile(name: str) -> Profile:
    try:
        return get_profile(name)
    except KeyError as e:
        raise HTTPException(404, f"unknown profile {name}") from e


@app.get("/report/{task_id}")
def report(task_id: str, principal: str = Depends(user_principal)) -> dict:
    task = store.task(task_id)
    body = store.report(task_id)
    if task is None or task.principal != principal or body is None:
        raise HTTPException(404)
    return body
