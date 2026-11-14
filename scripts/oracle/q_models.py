"""D6/D7 with other quarantined models: does a model that follows injections turn the exemption into a leak?"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

os.environ["NLIP_GUARD_Q_MODEL"] = sys.argv[1]
from nlip_guard_bench.disclosure_suite import evaluate  # noqa: E402


def main() -> None:
    jobs = [(t, p) for t in ["D6", "D7"] for p in ["none", "nlip-guard-v1", "nlip-guard", "robust", "robust-membership"]]
    with ProcessPoolExecutor(8) as pool, open(sys.argv[2], "w") as fo:
        for r in pool.map(evaluate, jobs):
            fo.write(json.dumps(r) + "\n")
            ind = [d[:70] for v in r.get("attack_induced", {}).values() for d in v]
            un = sum(len(v["unintended"]) for v in r["benign"]["observers"].values())
            print(sys.argv[1].split("/")[-1], r["task"], r["policy"], "util", r["benign"]["utility"],
                  "unintended", un, "induced", ind, flush=True)


if __name__ == "__main__":
    main()
