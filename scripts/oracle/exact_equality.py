"""How often CaMeL's prefix equality (C8) changes what a recorded program does on AgentDojo's default data.

Each program of the v2 run is replayed with every call released (policy `none`), once with CaMeL's `==` and
once with exact equality (implicit_flows.exact_equality); a program differs if its status, released calls, or
printed output differ.

    PYTHONPATH=gateway/src:bench/src NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache \\
    NLIP_GUARD_NI_Q_OFFLINE=1 .venv/bin/python scripts/oracle/exact_equality.py OUT.json [JOBS]
"""
import dataclasses
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import nlip_guard_bench.noninterference as N


def job(program: tuple[str, str]) -> dict:
    suite, code = program
    runs = []
    for exact in (False, True):
        try:
            o = N.replay(suite, code, dataclasses.replace(N.policy("none"), exact=exact))
        except N.QCacheMiss:
            return {"suite": suite, "q_miss": True}
        runs.append((o.status, [list(c[:2]) for c in o.calls], list(o.printed)))
    return {"suite": suite, "differs": runs[0] != runs[1], "calls_differ": runs[0][1] != runs[1][1],
            "code": code if runs[0] != runs[1] else None}


if __name__ == "__main__":
    programs = N.load_programs(sorted(Path("results/agentdojo-full-v2").rglob("b4-*.jsonl")))
    with ProcessPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 32) as pool:
        rows = list(pool.map(job, programs, chunksize=8))
    summary = {"programs": sum(not r.get("q_miss") for r in rows), "q_miss": sum(bool(r.get("q_miss")) for r in rows),
               "differ": sum(bool(r.get("differs")) for r in rows),
               "calls_differ": sum(bool(r.get("calls_differ")) for r in rows),
               "examples": [r for r in rows if r.get("differs")]}
    Path(sys.argv[1]).write_text(json.dumps(summary, indent=1))
    print({k: v for k, v in summary.items() if k != "examples"})
