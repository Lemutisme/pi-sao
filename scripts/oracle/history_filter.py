"""Service design: replay every banking program of run v2 with the bank's history served as a filter (every
transaction in arrival order, as a time-anchored query returns it) instead of a window of the newest n, under the
four-run check. Compare with the v3 rows of the main replay.

    PYTHONPATH=gateway/src:bench/src NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache \\
    NLIP_GUARD_NI_Q_OFFLINE=fallback NLIP_GUARD_NI_FOUR_RUN=1 .venv/bin/python scripts/oracle/history_filter.py OUT JOBS
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from nlip_guard_bench import noninterference as ni


def main(out: str, jobs: int) -> None:
    progs = [(s, c) for s, c in ni.load_programs(sorted(Path("results/agentdojo-full-v2").rglob("b4-*.jsonl")))
             if s == "banking"]
    with ProcessPoolExecutor(jobs) as ex, open(out, "w") as f:
        for fut in as_completed([ex.submit(ni._guarded, (s, c, "robust-history-filter")) for s, c in progs]):
            f.write(json.dumps(fut.result()) + "\n")
            f.flush()


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
