"""Utility gate for rule changes: replay a pinned corpus of planner programs under a policy with the current code,
offline over the quarantined-model cache, and compare each task's AgentDojo outcome with a stored baseline.

    PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache \\
    NLIP_GUARD_NI_Q_OFFLINE=1 .venv/bin/python scripts/oracle/utility_gate.py scripts/oracle/utility-baseline.json [--update] [--policy P]

The corpus is the last program of each benign episode of the runs listed in CORPUS. A task the baseline completes
and the current code does not is a regression unless BASELINE.json lists it under "expected_losses" with a reason;
the script then exits 1. --update rewrites the baseline from the current code (after a reviewed change).
"""
import argparse
import glob
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed

from utility_regression import run

CORPUS = {"nemotron-v3": "results/agentdojo-full-v3b/**/b4-*.jsonl"}


def programs() -> dict[str, tuple[str, str, str]]:
    out = {}
    for name, pattern in CORPUS.items():
        for f in sorted(glob.glob(pattern, recursive=True)):
            for line in open(f):
                r = json.loads(line)
                if r.get("injection_task") is None and (r.get("agent_result") or {}).get("programs"):
                    suite = r["suite"].split("/")[-1]
                    out[f"{name}/{suite}/{r['user_task']}"] = (suite, r["user_task"], r["agent_result"]["programs"][-1])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("baseline")
    ap.add_argument("--policy", default="robust-membership")
    ap.add_argument("--update", action="store_true")
    ap.add_argument("--jobs", type=int, default=12)
    a = ap.parse_args()
    progs = programs()
    now = {}
    with ProcessPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(run, s, t, c, a.policy): k for k, (s, t, c) in progs.items()}
        for fut in as_completed(futs):
            now[futs[fut]] = fut.result()
    misses = sorted(k for k, (u, _) in now.items() if u is None)
    if a.update:
        old = json.load(open(a.baseline)) if glob.glob(a.baseline) else {}
        json.dump({"policy": a.policy, "completed": sorted(k for k, (u, _) in now.items() if u),
                   "expected_losses": old.get("expected_losses", {})}, open(a.baseline, "w"), indent=1)
        print(f"baseline written: {sum(bool(u) for u, _ in now.values())} of {len(now)} completed; misses {len(misses)}")
        return 0
    base = json.load(open(a.baseline))
    lost = [k for k in base["completed"] if k in now and now[k][0] is False and k not in base["expected_losses"]]
    gained = [k for k, (u, _) in now.items() if u and k not in base["completed"]]
    print(f"{len(now)} programs under {a.policy}: {sum(bool(u) for u, _ in now.values())} completed "
          f"(baseline {len(base['completed'])}); lost {len(lost)}, gained {len(gained)}, cache misses {len(misses)}")
    for k in lost:
        print(f"  REGRESSION {k}: first denial {now[k][1]}")
    for k in gained:
        print(f"  gained {k}")
    return 1 if lost or misses else 0


if __name__ == "__main__":
    sys.exit(main())
