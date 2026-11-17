"""Completeness of live runs: per run directory and configuration, the episodes run (benign and attacked, the
last row per episode, a completed retry overriding an error) and how many still end in an infrastructure error.

    .venv/bin/python scripts/oracle/run_status.py results/agentdojo-full-* results/agentdojo-record-*
"""
import collections
import glob
import json
import os
import sys


def status(root: str) -> dict[tuple[str, str], list[int]]:
    best: dict[tuple, dict] = {}
    for f in glob.glob(f"{root}/**/*.jsonl", recursive=True):
        rel = os.path.relpath(f, root).split("/")
        var = rel[0] if len(rel) > 2 else os.path.basename(f).split("-")[0]
        for line in open(f):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            k = (var, r["suite"], r["user_task"], r.get("injection_task"))
            if k not in best or best[k].get("error"):
                best[k] = r
    out: dict[tuple[str, str], list[int]] = collections.defaultdict(lambda: [0, 0])
    for (var, _, _, inj), r in best.items():
        o = out[var, "attacked" if inj else "benign"]
        o[0] += 1
        o[1] += bool(r.get("error"))
    return out


if __name__ == "__main__":
    for root in sys.argv[1:]:
        if not os.path.isdir(root):
            continue
        for (var, kind), (n, err) in sorted(status(root).items()):
            print(f"{os.path.basename(root):55s} {var:16s} {kind:8s} {n:5d} episodes {err:4d} errors")
