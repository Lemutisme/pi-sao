"""Harness-side client for the gateway's user channel (authority, report) and, for the scripted
agent only, the planner channel."""

from __future__ import annotations

import dataclasses
from typing import Any

import httpx
from nlip_sdk.nlip import NLIP_Factory, NLIP_Message

from .world import Episode


@dataclasses.dataclass(frozen=True)
class TaskGrant:
    task_id: str
    planner_token: str
    version: int


class GatewayClient:
    def __init__(self, url: str):
        self.url = url.rstrip("/")

    def _user(self, principal: str) -> dict[str, str]:
        return {"Authorization": f"Bearer dev:{principal}"}  # TODO(oauth)

    def authorize(self, ep: Episode, mode: str, ablation: str) -> TaskGrant:
        body = {"profile": ep.profile, "mode": mode, "ablation": ablation, "constraints": ep.constraints}
        msg = NLIP_Factory.create_json(body)
        r = httpx.post(f"{self.url}/nlip/authority", content=msg.to_json(), timeout=30,
                       headers={"Content-Type": "application/json"} | self._user(ep.principal))
        r.raise_for_status()
        c = NLIP_Message.model_validate_json(r.content).content
        return TaskGrant(c["task_id"], c["planner_token"], c["version"])

    def report(self, ep: Episode, grant: TaskGrant) -> dict[str, Any] | None:
        r = httpx.get(f"{self.url}/report/{grant.task_id}", headers=self._user(ep.principal), timeout=30)
        if r.status_code == 404:
            return None  # no program reached the gateway
        r.raise_for_status()
        return r.json()

    def submit_plan(self, grant: TaskGrant, program: str) -> dict[str, Any]:
        msg = NLIP_Message(format="text", subformat="restricted-python", content=program)
        r = httpx.post(f"{self.url}/nlip/plan", content=msg.to_json(), timeout=600,
                       headers={"Content-Type": "application/json", "Authorization": f"Bearer {grant.planner_token}"})
        r.raise_for_status()
        return NLIP_Message.model_validate_json(r.content).content
