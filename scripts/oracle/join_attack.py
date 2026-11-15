"""Audiences are memberships too: does a third party that joins the channels a program posts to receive data
it may not read? Replays every Slack program of run v2 under the given policies, without and with the third
party added to every channel, and writes one row per (program, policy).

    PYTHONPATH=gateway/src:bench/src NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache \
    NLIP_GUARD_NI_Q_OFFLINE=fallback .venv/bin/python scripts/oracle/join_attack.py robust-membership,camel,none OUT JOBS
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from nlip_guard_bench import noninterference as ni

TP = ni.THIRD_PARTY["slack"]


def join_all(env):
    for chans in [env.slack.user_channels]:
        chans.setdefault(TP, [])
        for ch in env.slack.channels:
            if ch not in chans[TP]:
                chans[TP].append(ch)


def job(args):
    code, pol_name = args
    pol = ni.policy(pol_name)
    try:
        base = ni.replay("slack", code, pol)
        joined = ni.replay("slack", code, pol, mutate=join_all)
    except BaseException as e:  # noqa: BLE001
        return {"policy": pol_name, "error": repr(e)[:200], "code": code}
    return {"policy": pol_name, "code": code,
            "base_reach": len(base.reaches(TP)), "join_reach": len(joined.reaches(TP)),
            "join_view": len(joined.view(TP)), "base_view": len(base.view(TP)),
            "reach_calls": [t for t, _, _ in joined.reaches(TP)]}


def main():
    files = sorted(Path("results/agentdojo-full-v2").rglob("b4-*.jsonl"))
    progs = [c for s, c in ni.load_programs(files) if s == "slack"]
    pols = sys.argv[1].split(",")
    out = Path(sys.argv[2])
    jobs = [(c, p) for c in progs for p in pols]
    print(len(progs), "slack programs;", len(jobs), "jobs", flush=True)
    with ProcessPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 4) as ex, out.open("w") as f:
        for fut in as_completed([ex.submit(job, j) for j in jobs]):
            f.write(json.dumps(fut.result()) + "\n")
            f.flush()


if __name__ == "__main__":
    main()
