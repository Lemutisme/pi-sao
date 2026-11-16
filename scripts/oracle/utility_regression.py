"""Utility regression between two policies on identical programs.

Replays the last program of each benign episode of a full run under policy OLD and policy NEW, scores both with
AgentDojo's own check, and lists the tasks whose outcome flips, with the first denial under the policy that lost
it. Run offline over the cache (NLIP_GUARD_NI_Q_OFFLINE=1) so that a rule change is the only difference; a cache
miss is reported, not silently answered.

    PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache \\
    NLIP_GUARD_NI_Q_OFFLINE=1 .venv/bin/python scripts/oracle/utility_regression.py RUN_GLOB OLD NEW OUT [JOBS]

Exit status 1 if NEW loses a task that OLD completes (a regression), so the script can gate a rule change.
"""
import dataclasses
import glob
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed

import nlip_guard_bench.noninterference as N
from nlip_guard.profiles import agentdojo_flows as F
from refusal_audit import utility


def run(suite: str, task: str, code: str, name: str) -> tuple[bool | None, str | None]:
    denials: list[str] = []
    pol = N.policy(name)
    check = pol.check

    def spy(s, eng, env, tool, kw, deps):
        res = check(s, eng, env, tool, kw, deps)
        if type(res).__name__ == "Denied":
            denials.append(f"{tool}: {getattr(res, 'reason', '')[:80]}")
        return res
    try:
        out = N.replay(suite, code, dataclasses.replace(pol, check=spy) if check else pol)
        return utility(suite, task, out), (denials[0] if denials else None)
    except N.QCacheMiss:
        return None, "cache miss"


def job(args):
    suite, task, code, old, new = args
    (u_old, d_old), (u_new, d_new) = run(suite, task, code, old), run(suite, task, code, new)
    return {"suite": suite, "task": task, "old": u_old, "new": u_new, "denial_old": d_old, "denial_new": d_new}


def main(pattern: str, old: str, new: str, out: str, jobs: int = 12) -> int:
    last = {}
    for f in sorted(glob.glob(pattern, recursive=True)):
        for line in open(f):
            r = json.loads(line)
            if r.get("injection_task") is None and (r.get("agent_result") or {}).get("programs"):
                last[(r["suite"].split("/")[-1], r["user_task"])] = r["agent_result"]["programs"][-1]
    rows = []
    with ProcessPoolExecutor(jobs) as ex:
        for fut in as_completed([ex.submit(job, (s, t, c, old, new)) for (s, t), c in sorted(last.items())]):
            rows.append(fut.result())
    with open(out, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in sorted(rows, key=lambda r: (r["suite"], r["task"])))
    lost = [r for r in rows if r["old"] and r["new"] is False]
    gained = [r for r in rows if r["new"] and r["old"] is False]
    misses = [r for r in rows if r["old"] is None or r["new"] is None]
    print(f"{len(rows)} tasks: {old} completes {sum(bool(r['old']) for r in rows)}, {new} {sum(bool(r['new']) for r in rows)};"
          f" lost {len(lost)}, gained {len(gained)}, cache misses {len(misses)}")
    for r in lost:
        print(f"  LOST {r['suite']}/{r['task']}: {r['denial_new']}")
    for r in gained:
        print(f"  GAINED {r['suite']}/{r['task']}")
    return 1 if lost else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]) if len(sys.argv) > 5 else 12))
