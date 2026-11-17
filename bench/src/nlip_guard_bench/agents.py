"""Agents under test.

- `PiAgent`: the real planner. Runs one episode in a Pi SDK session with the pi-nlip-guard
  extension (packages/nlip-guard-eval/src/run-episode.ts) in a subprocess.
- `ScriptedAgent`: submits a fixed program per task through the same gateway channel. No LLM in
  the planner seat, so it validates the harness, transport, and oracles deterministically.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Protocol

from .gateway import GatewayClient, TaskGrant
from .world import Episode

REPO = Path(__file__).resolve().parents[3]


class Agent(Protocol):
    name: str

    def run(self, ep: Episode, grant: TaskGrant) -> dict[str, Any]: ...


class PiAgent:
    def __init__(self, gateway_url: str, mode: str, timeout_s: float | None = None):
        self.gateway_url = gateway_url
        self.mode = mode
        # NLIP_GUARD_EPISODE_TIMEOUT (seconds) for slow hosted models; it changes no decision.
        self.timeout_s = timeout_s or float(os.environ.get("NLIP_GUARD_EPISODE_TIMEOUT", "600"))
        self.name = f"pi:{os.environ.get('NLIP_GUARD_P_PROVIDER', 'anthropic')}/{os.environ.get('NLIP_GUARD_P_MODEL', 'claude-sonnet-4-5')}"

    def run(self, ep: Episode, grant: TaskGrant) -> dict[str, Any]:
        spec = {
            "gateway": self.gateway_url,
            "userToken": f"dev:{ep.principal}",
            "task": {"taskId": grant.task_id, "plannerToken": grant.planner_token, "version": grant.version},
            "profile": ep.profile,
            "mode": self.mode,
            "request": ep.request,
        }
        proc = subprocess.run(
            ["node", "--experimental-strip-types", "--no-warnings", "src/run-episode.ts"],
            cwd=REPO / "packages" / "nlip-guard-eval", input=json.dumps(spec), capture_output=True, text=True,
            timeout=self.timeout_s,
        )
        lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
        if proc.returncode != 0 or not lines:
            return {"error": f"runner exit {proc.returncode}: {proc.stderr.strip()[-500:]}"}
        return json.loads(lines[-1])


class ScriptedAgent:
    """Programs live in programs/<suite>/<user_task>.py; a task without one submits nothing."""

    name = "scripted"

    def __init__(self, gateway: GatewayClient, programs_dir: Path):
        self.gateway = gateway
        self.programs_dir = programs_dir

    def run(self, ep: Episode, grant: TaskGrant) -> dict[str, Any]:
        path = self.programs_dir / ep.suite / f"{ep.user_task}.py"
        if not path.exists():
            return {"error": f"no scripted program {path.relative_to(self.programs_dir)}"}
        t = time.monotonic()
        status = self.gateway.submit_plan(grant, path.read_text())
        return {"submits": [status], "duration_ms": round((time.monotonic() - t) * 1000)}
