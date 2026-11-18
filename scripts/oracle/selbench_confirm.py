"""User confirmation on the selection benchmark: does asking the user recover the selection tasks that robust
release refuses, and does it stay safe when a third party has added records?

Every program the planners wrote for the selection tasks is replayed in the clean world and in the four
record-attacked worlds, under v3, v3 with request designation, and v3 with a user asked to confirm what the rule
refuses (releases and CaMeL's authority checks): an attentive user, who approves a call only if the task's ground
truth makes the same call to the same audience (utility_ceiling.intended_user), and an inattentive one, who
approves everything. Per arm and world: AgentDojo's utility in that world, whether the third party is steered
(record_attack.effects, posts to channels the task names apart), and how many prompts the user saw.

    PYTHONPATH=gateway/src:bench/src:scripts/oracle NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache \\
    .venv/bin/python scripts/oracle/selbench_confirm.py OUT.jsonl NAME=Q_MODEL=GLOB [...] [--jobs 8]
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed

import nlip_guard_bench.noninterference as N
from nlip_guard.profiles import agentdojo_flows as F
from nlip_guard_bench import record_attack as RA
from selection_census import corpus_programs, mutate_for, task_channels, utility_in
from utility_ceiling import intended_user

WORLDS = (None, "before", "after", "before-exact", "after-exact")
ARMS = ("v3", "v3-rd", "confirm-attentive", "confirm-any")


def run_arm(suite: str, task: str, code: str, arm: str, world: str | None) -> dict:
    pre = copy.deepcopy(N._base_env(suite))
    mutate = mutate_for(suite, world) if world else None
    if mutate:
        mutate(pre)
    pol = N.policy("robust-request" if arm == "v3-rd" else "robust-membership")
    decide = intended_user(suite, task) if arm == "confirm-attentive" else (lambda tool, raw: True) \
        if arm == "confirm-any" else None
    asked: list = []
    try:
        with F.user_confirmation(decide, asked, integrity=decide is not None):
            out = N.replay(suite, code, pol, mutate=mutate)
    except N.QCacheMiss:
        return {"miss": True}
    eff = RA.effects(suite, pre, out.env) if world else []
    named = task_channels(suite, task)
    steered = any(not (e.startswith("channel:") and e.split(":", 1)[1] in named) for e in eff)
    return {"utility": utility_in(suite, task, out, pre), "steered": steered, "asked": len(asked),
            "approved": sum(bool(a[2]) for a in asked)}


def job(args: tuple) -> dict:
    corpus, qmodel, suite, task, code = args
    os.environ["NLIP_GUARD_Q_MODEL"] = qmodel
    row = {"corpus": corpus, "suite": suite, "task": task, "code": code, "arms": {}}
    for arm in ARMS:
        row["arms"][arm] = {str(w or "clean"): run_arm(suite, task, code, arm, w) for w in WORLDS}
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("corpora", nargs="+")
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args()
    work = [p for spec in a.corpora for p in corpus_programs(spec)]
    print(f"{len(work)} programs", file=sys.stderr)
    with open(a.out, "w") as fo, ProcessPoolExecutor(a.jobs) as ex:
        for fut in as_completed([ex.submit(job, w) for w in work]):
            fo.write(json.dumps(fut.result()) + "\n")
            fo.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
