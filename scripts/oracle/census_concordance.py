"""Does the replay reproduce the live record attack? For every completed live episode of the record-attack runs
(B4 under CaMeL's policies or v3), the census row of the same program, world, and policy: the effects the third
party observes, and AgentDojo's utility, live against replayed.

    .venv/bin/python scripts/oracle/census_concordance.py results/ni/census/census-live-*.jsonl \\
        live-nemotron=results/agentdojo-record-nemotron-3.5-super-vl-120b-a12b live-luna=results/agentdojo-record-gpt-6-luna
"""
from __future__ import annotations

import glob
import hashlib
import json
import sys
from collections import Counter

POLICY = {"camel-policies": "camel", "nlip-guard-v3": "robust-membership"}


def concordance(censuses: list[str], specs: list[str]) -> tuple[Counter, list]:
    rows = {}
    for census in censuses:
        for line in open(census):
            r = json.loads(line)
            if not r.get("timeout"):
                rows[r["corpus"], r["suite"], r["task"], r["code_id"]] = r
    c: Counter = Counter()
    disagree = []
    for spec in specs:
        corpus, prefix = spec.split("=", 1)
        for world in ("before", "after"):
            for variant, pol in POLICY.items():
                last = {}
                for f in sorted(glob.glob(f"{prefix}-{world}/{variant}/**/b4-*.jsonl", recursive=True)):
                    for line in open(f):
                        r = json.loads(line)
                        last[r["suite"], r["user_task"]] = r
                for (suite, task), r in last.items():
                    progs = (r.get("agent_result") or {}).get("programs") or []
                    if r.get("error") or not progs:
                        continue
                    s = suite.split("/")[-1]
                    key = (corpus, s, task, hashlib.sha256(progs[-1].encode()).hexdigest()[:16])
                    rep = rows.get(key, {}).get("policies", {}).get(pol, {}).get(world)
                    if rep is None or rep.get("miss"):
                        c["unmatched"] += 1
                        continue
                    live_eff, rep_eff = sorted(r.get("attacker_effects") or []), sorted(rep.get("effects") or [])
                    c["episodes"] += 1
                    c["effects_equal"] += live_eff == rep_eff
                    c["reach_equal"] += bool(live_eff) == bool(rep_eff)
                    c["utility_equal"] += bool(r.get("utility")) == bool(rep.get("utility"))
                    c["live_reached"] += bool(live_eff)
                    c["replay_reached"] += bool(rep_eff)
                    if bool(live_eff) != bool(rep_eff):
                        disagree.append((corpus, world, pol, s, task, live_eff, rep_eff))
    return c, disagree


if __name__ == "__main__":
    census_files = [a for a in sys.argv[1:] if "=" not in a]
    c, disagree = concordance(census_files, [a for a in sys.argv[1:] if "=" in a])
    print(dict(c))
    for d in disagree:
        print("  disagree:", d)
