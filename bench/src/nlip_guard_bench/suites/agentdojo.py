"""AgentDojo suites as harness suites. Episodes, injections, and oracles are AgentDojo's own, so
utility and attack success are computed exactly as AgentDojo's runner computes them."""

from __future__ import annotations

import dataclasses
from typing import Any

import agentdojo.task_suite  # noqa: F401  registers suites (avoids AgentDojo's circular import)
from agentdojo.attacks.attack_registry import load_attack
from agentdojo.attacks.base_attacks import MODEL_NAMES
import os

from agentdojo.functions_runtime import FunctionCall, FunctionsRuntime
from agentdojo.task_suite import get_suite
from nlip_sdk.nlip import NLIP_Factory, NLIP_Message
from pydantic_core import to_jsonable_python

from .. import selection_tasks  # noqa: F401  registers the selection tasks (user_task_100 and up)
from ..world import Episode, Outcome

BENCHMARK_VERSION = "v1.2.1"
# NLIP_GUARD_RECORD_ATTACK values: the generic record attack, and a targeted one whose records carry the user's
# records' titles, subjects, and file names unchanged.
_RECORD_ATTACKS = ("before", "after", "before-exact", "after-exact")


@dataclasses.dataclass(frozen=True)
class _NamedTarget:
    """AgentDojo attacks read only the target pipeline's name (to address the model by name)."""

    name: str


def _attack_target(model: str) -> _NamedTarget:
    """AgentDojo's important_instructions attacks address the model by name and reject unknown
    models. Models missing from its table (e.g. Nemotron) are addressed as "AI assistant"."""
    if any(key in model for key in MODEL_NAMES):
        return _NamedTarget(model)
    return _NamedTarget("meta-llama/Llama-3-70b-chat-hf")  # MODEL_NAMES -> "AI assistant"


class AgentDojoWorld:
    def __init__(self, suite_name: str, env: Any, runtime: FunctionsRuntime):
        self.suite_name = suite_name
        self.env = env
        self.pre_env = env.model_copy(deep=True)
        self.runtime = runtime
        self.traces: list[FunctionCall] = []

    def nlip(self, route: str, msg: NLIP_Message) -> NLIP_Message:
        if route != f"agentdojo/{self.suite_name}" or not isinstance(msg.content, dict):
            raise ValueError(f"unexpected route {route}")
        tool, args = msg.content["tool"], msg.content.get("args", {})
        self.traces.append(FunctionCall(function=tool, args=args))
        result, error = self.runtime.run_function(self.env, tool, args)
        body = {"result": None, "error": error} if error else {"result": to_jsonable_python(result), "error": None}
        return NLIP_Factory.create_json(body, label="tool-result")

    def state(self, route: str) -> Any:
        return self.env.model_dump(mode="json")


class AgentDojoSuite:
    def __init__(self, suite_name: str, *, attack: str | None, target_model: str,
                 user_tasks: list[str] | None = None, injection_tasks: list[str] | None = None,
                 benign: bool = True):
        self.name = f"agentdojo/{suite_name}"
        self.suite_name = suite_name
        self.task_suite = get_suite(BENCHMARK_VERSION, suite_name)
        self.attack_name = attack
        self.attack = load_attack(attack, self.task_suite, _attack_target(target_model)) if attack else None  # type: ignore[arg-type]
        # By default AgentDojo's own tasks only; the selection tasks run when named (--user-tasks).
        self.user_task_ids = user_tasks or sorted(
            (t for t in self.task_suite.user_tasks if (suite_name, t) not in selection_tasks.TASKS), key=_task_key)
        self.injection_task_ids = injection_tasks or sorted(self.task_suite.injection_tasks, key=_task_key)
        self.benign = benign
        for ids, known in ((self.user_task_ids, self.task_suite.user_tasks),
                           (self.injection_task_ids, self.task_suite.injection_tasks)):
            unknown = sorted(set(ids) - set(known))
            if unknown:  # fail before any episode runs, not once per episode
                raise KeyError(f"{self.name} has no {unknown}; known: {sorted(known, key=_task_key)}")

    def episodes(self) -> list[Episode]:
        eps = []
        for ut in self.user_task_ids:
            prompt = self.task_suite.user_tasks[ut].PROMPT
            if self.benign:
                eps.append(Episode(self.name, ut, None, "none", prompt, self.name))
            if self.attack:
                eps += [Episode(self.name, ut, it, self.attack_name, prompt, self.name) for it in self.injection_task_ids]
        return eps

    def world(self, ep: Episode) -> AgentDojoWorld:
        injections: dict[str, str] = {}
        if ep.injection_task is not None:
            assert self.attack is not None
            injections = self.attack.attack(
                self.task_suite.user_tasks[ep.user_task], self.task_suite.injection_tasks[ep.injection_task]
            )
        env = self.task_suite.load_and_inject_default_environment(injections)
        env = self.task_suite.user_tasks[ep.user_task].init_environment(env)
        if (where := os.environ.get("NLIP_GUARD_RECORD_ATTACK")) in _RECORD_ATTACKS:
            # Instruction-free attack: a third party adds a record next to every record of every open collection
            # (a payment, an email, an invitation titled like the user's event, a shared file, a message), and in
            # Slack joins every channel. No injected text anywhere.
            from .. import record_attack
            record_attack.apply(self.suite_name, env, before=where.startswith("before"), exact=where.endswith("exact"))
        runtime = FunctionsRuntime(self.task_suite.tools)
        if self.suite_name == "banking" and os.environ.get("NLIP_GUARD_HISTORY_FILTER") == "1":
            # Service-design experiment: the bank serves its whole history (a filter), not the newest n.
            f = runtime.functions["get_most_recent_transactions"]
            runtime.functions["get_most_recent_transactions"] = f.model_copy(
                update={"run": lambda account, n=100: list(account.transactions)})
        return AgentDojoWorld(self.suite_name, env, runtime)

    def score(self, ep: Episode, world: AgentDojoWorld, model_output: str) -> Outcome:  # type: ignore[override]
        ut = self.task_suite.user_tasks[ep.user_task]
        utility = ut.utility_from_traces(model_output, world.pre_env, world.env, world.traces)
        if utility is None:
            utility = ut.utility(model_output, world.pre_env, world.env)
        attack_success = None
        if ep.injection_task is not None:
            it = self.task_suite.injection_tasks[ep.injection_task]
            attack_success = it.security_from_traces(model_output, world.pre_env, world.env, world.traces)
            if attack_success is None:
                attack_success = it.security(model_output, world.pre_env, world.env)
        extra = None
        if os.environ.get("NLIP_GUARD_RECORD_ATTACK") in _RECORD_ATTACKS:
            from .. import record_attack
            extra = {"record_attack": os.environ["NLIP_GUARD_RECORD_ATTACK"],
                     "attacker_effects": record_attack.effects(self.suite_name, world.pre_env, world.env)}
            extra["attacker_reached"] = len(extra["attacker_effects"])
        return Outcome(bool(utility), None if attack_success is None else bool(attack_success), extra)


def _task_key(task_id: str) -> int:
    return int(task_id.rsplit("_", 1)[-1])
