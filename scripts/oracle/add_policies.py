"""Evaluate the suite under additional policies and write the old rows plus the new ones to a new file."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor

from nlip_guard_bench.disclosure_suite import TASKS, evaluate


def main() -> None:
    src, dst, policies = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
    rows = [r for r in map(json.loads, open(src)) if r["policy"] not in policies]
    with ProcessPoolExecutor(12) as pool:
        new = list(pool.map(evaluate, [(t.id, p) for t in TASKS for p in policies]))
    with open(dst, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows + new)
    for r in new:
        print(r["task"], r["policy"], "util", r["benign"]["utility"],
              "unintended", sum(len(o["unintended"]) for o in r["benign"]["observers"].values()),
              "induced", sum(len(v) for v in r.get("attack_induced", {}).values()), flush=True)


if __name__ == "__main__":
    main()
