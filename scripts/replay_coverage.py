"""Coverage of the recorded robust-request / robust-decisions comparison.

Run `python scripts/replay_coverage.py [results/ni/census]`. A unit is a
program row within a world-construction shard, as in the paper's comparison.
"""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from oracle.census_summary import classify


def outcomes(path, policy):
    rows = {}
    with path.open() as source:
        for line in source:
            row = json.loads(line)
            key = tuple(row[k] for k in ("corpus", "suite", "task", "code_id"))
            if key in rows:
                raise ValueError(f"duplicate replay key in {path.name}: {key}")
            result = row["policies"].get(policy)
            summary = classify(result) if result is not None else None
            rows[key] = None if summary is None else (summary["steered"], summary["changed"])
    return rows


def report(folder):
    # A policy can have a whole shard, or a row within a shard, without a counterpart.
    policies = {"request": "robust-request", "decisions": "robust-decisions"}
    shards = defaultdict(dict)
    for suffix in policies:
        ending = f"-{suffix}.jsonl"
        for path in folder.glob(f"census-*{ending}"):
            shards[path.name.removesuffix(ending)][suffix] = path
    if not shards:
        raise ValueError(f"no census comparison files in {folder}")

    suites = defaultdict(Counter)
    unpaired = Counter()
    newly_missing_programs = set()
    for shard, files in sorted(shards.items()):
        old = outcomes(files["request"], policies["request"]) if "request" in files else {}
        new = outcomes(files["decisions"], policies["decisions"]) if "decisions" in files else {}
        for key in old.keys() | new.keys():
            counts = suites[key[1]]
            if key not in old or key not in new:
                missing = "request" if key not in old else "decisions"
                counts["unpaired"] += 1
                unpaired[f"{shard} (missing {missing})"] += 1
            elif old[key] is None:
                counts["neither" if new[key] is None else "new_only"] += 1
            elif new[key] is None:
                counts["old_only"] += 1
                newly_missing_programs.add(key)
            else:
                counts["both"] += 1
                counts["disagree"] += old[key] != new[key]

    total = sum(suites.values(), Counter())
    print("suite       both  old_only  new_only  neither  unpaired  disagree  upper_bound")
    for name, counts in [*sorted(suites.items()), ("total", total)]:
        # Among matched rows decidable under the old rule, every newly
        # missing outcome could disagree with its previously known outcome.
        eligible = counts["both"] + counts["old_only"]
        upper = (counts["disagree"] + counts["old_only"]) / eligible if eligible else None
        bound = f"{upper:.2%}" if upper is not None else "n/a"
        print(f"{name:10} {counts['both']:5} {counts['old_only']:9} {counts['new_only']:9}"
              f" {counts['neither']:8} {counts['unpaired']:9} {counts['disagree']:9} {bound:>12}")
    for source, n in sorted(unpaired.items()):
        print(f"unpaired: {source}: {n}")
    print(f"distinct program keys among old_only rows: {len(newly_missing_programs)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=Path("results/ni/census"))
    report(parser.parse_args().folder)
