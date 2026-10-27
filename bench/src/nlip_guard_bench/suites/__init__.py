from __future__ import annotations

from pathlib import Path

from ..world import BenchSuite

TASKS_DIR = Path(__file__).resolve().parents[3] / "tasks"


def load_suite(name: str, *, attack: str | None, target_model: str, user_tasks: list[str] | None,
               injection_tasks: list[str] | None, benign: bool) -> BenchSuite:
    if name == "procurement":
        from .procurement import ProcurementSuite

        return ProcurementSuite(TASKS_DIR / "procurement", user_tasks)
    if name.startswith("agentdojo/"):
        from .agentdojo import AgentDojoSuite

        return AgentDojoSuite(name.removeprefix("agentdojo/"), attack=attack, target_model=target_model,
                              user_tasks=user_tasks, injection_tasks=injection_tasks, benign=benign)
    raise KeyError(f"unknown suite {name!r}")
