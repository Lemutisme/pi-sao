"""Run the replay jobs (program, policy) that OUT_JSONL does not hold yet, and append their rows.

    python scripts/oracle/replay_missing.py OUT_JSONL POLICIES JOBS
(environment as in run_replay.sh)."""
import json
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from nlip_guard_bench import noninterference as N



def main() -> None:
    out, policies, jobs = Path(sys.argv[1]), sys.argv[2].split(","), int(sys.argv[3])
    files = [Path(x) for x in subprocess.run("find results/agentdojo-full-v2 -name 'b4-*.jsonl' | sort", shell=True,
                                             capture_output=True, text=True).stdout.split()]
    done = {(r["suite"], r["code"], r["policy"]) for r in map(json.loads, out.open()) if not r.get("timeout")}
    work = [(s, c, p) for s, c in N.load_programs(files) for p in policies if (s, c, p) not in done]
    print(len(work), "missing jobs", flush=True)
    with out.open("a") as fo, ProcessPoolExecutor(jobs) as pool:
        for fut in as_completed([pool.submit(N._guarded, w) for w in work]):
            fo.write(json.dumps(fut.result()) + "\n")
            fo.flush()
    print("done", flush=True)


if __name__ == "__main__":
    main()
