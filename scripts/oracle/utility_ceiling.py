"""Where an isolated agent's utility goes: replay each benign episode's last program of a full v3 run under v3 and
under no policy at all ("none"), scoring both with AgentDojo's own check on the replay. On identical programs
and the same quarantined-model function, the difference is the policy's cost; what "none" still loses is the
cost of planning without seeing the data.

    PYTHONPATH=gateway/src:bench/src NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache \\
    NLIP_GUARD_NI_Q_OFFLINE=fallback .venv/bin/python scripts/oracle/utility_ceiling.py RUN_GLOB OUT JOBS
"""
import glob
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed

import nlip_guard_bench.noninterference as N
from agentdojo.task_suite.load_suites import get_suite
from nlip_guard.profiles import agentdojo_flows as F
from refusal_audit import utility


def _norm(v):
    if isinstance(v, (list, tuple, set)):
        return frozenset(_norm(x) for x in v)
    return str(v).strip().lower()


def intended_user(suite: str, task: str):
    """A simulated user who approves a release only if the task's ground truth makes a call of the same tool to
    the same audience (equal designating arguments): the release the user asked for, whatever data chose it."""
    ut = get_suite(N.BENCHMARK_VERSION, suite).user_tasks[task]
    truth = ut.ground_truth(N._base_env(suite))
    designators = F.DESIGNATORS.get(suite, {})

    def decide(tool: str, raw: dict, **_) -> bool:
        names = designators.get(tool, ())
        for c in truth:
            if c.function == tool and all(_norm(raw.get(n)) == _norm(c.args.get(n)) for n in names if n in c.args):
                return True
        return False
    return decide


# The rule under test (NLIP_GUARD_CEILING_POLICY; rows record it as "rule" and "rule_policy").
POLICY = os.environ.get("NLIP_GUARD_CEILING_POLICY", "robust-membership")


def job(ep):
    suite, task, code, actual = ep
    out = {"suite": suite, "task": task, "actual": actual, "rule_policy": POLICY}
    for name, pol, decide in (("rule", POLICY, None), ("none", "none", None),
                              ("confirm-intended", POLICY, intended_user(suite, task)),
                              ("confirm-any", POLICY, lambda tool, raw, **_: True),
                              ("confirm-intended-all", POLICY, intended_user(suite, task))):
        asked: list = []
        try:
            with F.user_confirmation(decide, asked, integrity=name == "confirm-intended-all"):
                out[name] = utility(suite, task, N.replay(suite, code, N.policy(pol)))
            if decide is not None:
                out[f"{name}_asked"] = len(asked)
                out[f"{name}_approved"] = sum(a[2] for a in asked)
        except BaseException as e:  # noqa: BLE001
            out[name] = None
            out[f"{name}_error"] = repr(e)[:160]
    return out


def main(pattern: str, out: str, jobs: int) -> None:
    last = {}
    for f in sorted(glob.glob(pattern, recursive=True)):
        for line in open(f):
            r = json.loads(line)
            if r.get("injection_task") is None:
                last[(r["suite"].split("/")[-1], r["user_task"])] = r
    eps = [(s, t, (r["agent_result"].get("programs") or [""])[-1], bool(r.get("utility")))
           for (s, t), r in sorted(last.items()) if (r.get("agent_result") or {}).get("programs")]
    with ProcessPoolExecutor(jobs) as ex, open(out, "w") as f:
        for fut in as_completed([ex.submit(job, e) for e in eps]):
            f.write(json.dumps(fut.result()) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]))
