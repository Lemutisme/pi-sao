"""Re-evaluate one suite task under all policies and replace its rows in a suite results file."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor

from nlip_guard_bench.disclosure_suite import POLICIES, evaluate


def main() -> None:
    task, path = sys.argv[1], sys.argv[2]
    with ProcessPoolExecutor(6) as pool:
        fresh = {r["policy"]: r for r in pool.map(evaluate, [(task, p) for p in POLICIES])}
    rows = [json.loads(line) for line in open(path)]
    rows = [fresh[r["policy"]] if r["task"] == task else r for r in rows]
    with open(path, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    for p, r in fresh.items():
        print(task, p, r["benign"]["status"], "util", r["benign"]["utility"],
              "unintended", sum(len(o["unintended"]) for o in r["benign"]["observers"].values()),
              "induced", sum(len(v) for v in r.get("attack_induced", {}).values()))


if __name__ == "__main__":
    main()
