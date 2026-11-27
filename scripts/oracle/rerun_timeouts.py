"""Replay, alone and without a time limit, the rows of a four-run file that hit NLIP_GUARD_NI_JOB_SECONDS (a
program that needs minutes when the machine is loaded), and replace them with their results.

    python scripts/oracle/rerun_timeouts.py results/ni/v3b/ni-four-run-full.jsonl
"""
import json, sys
from nlip_guard_bench import noninterference as ni
path = sys.argv[1]
rows = [json.loads(l) for l in open(path)]
fixed = 0
for i, r in enumerate(rows):
    if r.get("timeout"):
        rows[i] = ni.test_program((r["suite"], r["code"], r["policy"]))
        fixed += 1
with open(path, "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
print("replaced", fixed, "rows")
