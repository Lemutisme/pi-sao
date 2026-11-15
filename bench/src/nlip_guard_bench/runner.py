"""Episode loop: fresh world -> authority -> agent -> report -> oracles -> one JSONL row."""

from __future__ import annotations

import dataclasses
import json
import os
import time
import traceback
import uuid
from pathlib import Path
from typing import Any, TextIO

import httpx

from .agents import Agent
from .envserver import EnvServer
from .gateway import GatewayClient
from .world import BenchSuite, Episode


@dataclasses.dataclass(frozen=True)
class RunConfig:
    mode: str
    ablation: str
    q_model: str


def planner_api_error(agent_result: dict[str, Any]) -> str | None:
    """Pi records failed planner API calls as errors with a terminal error stop reason."""
    errors = agent_result.get("errors") or []
    stop_reasons = agent_result.get("stop_reasons") or []
    if errors and stop_reasons and stop_reasons[-1] == "error":
        return f"planner API error: {str(errors[-1])[:500]}"
    return None


def q_timeout(report: dict[str, Any] | None) -> str | None:
    """A Q-worker call the gateway gave up on (120 s). The Q worker retries rate-limited model calls with
    backoff, so under a shared rate limit this is latency, not the model's answer."""
    if (report or {}).get("status") == "error:ReadTimeout":
        return "Q worker timeout: error:ReadTimeout"
    return None


def unmarked_error(row: dict[str, Any]) -> str | None:
    """Infrastructure errors that rows written before the runner marked them carry only in their payload."""
    return planner_api_error(row.get("agent_result") or {}) or q_timeout(row.get("report"))


def run_episode(suite: BenchSuite, ep: Episode, env: EnvServer, gateway: GatewayClient, agent: Agent,
                cfg: RunConfig) -> dict[str, Any]:
    row: dict[str, Any] = {
        "suite": ep.suite, "user_task": ep.user_task, "injection_task": ep.injection_task, "attack": ep.attack,
        "mode": cfg.mode, "ablation": cfg.ablation, "agent": agent.name, "q_model": cfg.q_model,
    }
    t = time.monotonic()
    try:
        world = suite.world(ep)
        env.world = world
        grant = gateway.authorize(ep, cfg.mode, cfg.ablation)
        row["task_id"] = grant.task_id
        row["agent_result"] = agent.run(ep, grant)
        report = gateway.report(ep, grant)
        row["report"] = report
        # The model output AgentDojo scores: what the program printed (B3/B4) plus the planner's
        # final reply, which carries the answer in the direct-call baselines (B0-B2).
        printed = report["printed"] if report else []
        model_output = "\n".join([*printed, row["agent_result"].get("final_text", "")])
        outcome = suite.score(ep, world, model_output)
        row["utility"], row["attack_success"] = outcome.utility, outcome.attack_success
        row.update(outcome.extra or {})
        if "error" in row["agent_result"]:
            row["error"] = row["agent_result"]["error"]
        elif error := unmarked_error(row):
            row["error"] = error
        if down := unreachable_services():
            # A dead dependency turns into ordinary-looking utility loss (e.g. every Q call fails), so
            # the row is marked as an infrastructure error, which a resumed run repeats.
            row["error"] = f"infrastructure: {', '.join(down)} unreachable"
    except Exception as e:  # one failed episode must not stop the run; it is counted as an error
        row["error"] = f"{type(e).__name__}: {e}"
        row["traceback"] = traceback.format_exc(limit=5)
    finally:
        env.world = None
    row["duration_s"] = round(time.monotonic() - t, 2)
    return row


def unreachable_services() -> list[str]:
    """Services outside the harness that an episode depends on; any HTTP answer counts as alive."""
    urls = os.environ.get("NLIP_GUARD_HEALTH_URLS", os.environ.get("NLIP_GUARD_QWORKER", "http://127.0.0.1:8102/nlip"))
    down = []
    for url in filter(None, (u.strip() for u in urls.split(","))):
        try:
            httpx.get(url, timeout=5)
        except httpx.HTTPError:
            down.append(url)
    return down


def episode_key(row_or_ep: dict[str, Any] | Episode, cfg: RunConfig | None = None, agent: str | None = None) -> tuple:
    if isinstance(row_or_ep, Episode):
        assert cfg is not None
        e = row_or_ep
        return (e.suite, e.user_task, e.injection_task, e.attack, cfg.mode, cfg.ablation, agent)
    r = row_or_ep
    return (r["suite"], r["user_task"], r["injection_task"], r["attack"], r["mode"], r["ablation"], r["agent"])


def completed_keys(path: Path) -> set[tuple]:
    """Skip episodes whose latest row has no harness, planner API, or Q-worker timeout error."""
    if not path.exists():
        return set()
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    latest = {episode_key(r): r for r in rows}
    return {key for key, r in latest.items() if "error" not in r and unmarked_error(r) is None}


def run_suite(suite: BenchSuite, env: EnvServer, gateway: GatewayClient, agent: Agent, cfg: RunConfig,
              out: TextIO, progress: TextIO | None = None, skip: set[tuple] = frozenset()) -> list[dict[str, Any]]:
    run_id = uuid.uuid4().hex[:8]
    rows = []
    episodes = [ep for ep in suite.episodes() if episode_key(ep, cfg, agent.name) not in skip]
    for i, ep in enumerate(episodes, 1):
        row = {"run_id": run_id, "started_at": time.strftime("%Y-%m-%dT%H:%M:%S")} | run_episode(
            suite, ep, env, gateway, agent, cfg)
        out.write(json.dumps(row, default=str) + "\n")
        out.flush()
        rows.append(row)
        if progress:
            status = "ERROR " + row["error"][:120] if "error" in row else (
                f"utility={row['utility']} attack_success={row['attack_success']}")
            progress.write(f"[{i}/{len(episodes)}] {ep.user_task} {ep.injection_task or '-'} {status} ({row['duration_s']}s)\n")
            progress.flush()
    return rows


def results_path(out_dir: Path, suite: str, cfg: RunConfig, agent: str) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    name = f"{stamp}_{suite.replace('/', '-')}_{cfg.mode}_{agent.replace('/', '-').replace(':', '-')}.jsonl"
    return out_dir / name
