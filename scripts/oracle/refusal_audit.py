"""Why v3 refuses AgentDojo third-party tasks, one task at a time.

The tasks are those whose program releases a third-party action when everything is released (policy
`none`) but not under v3, in the 2x2 robustness replays. For each, the script replays
the program under v3 and records the first denied call that reaches an audience: the tool, the reason, its
class (`designator`, `data`, or `integrity`, as in why_denied.py), whether the audience is the public,
whether v3 itself trusts every value the call depends on (then only CaMeL's own integrity rules deny it),
the untrusted origins that reach it, and whether the membership of a collection is the only one (the call
depends on which records a collection holds, and on nothing else that another party wrote). It also scores the replay under `none` with AgentDojo's own
utility check, since a released action need not complete the task.

    PYTHONPATH=gateway/src:bench/src NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache \\
    NLIP_GUARD_NI_Q_OFFLINE=1 .venv/bin/python scripts/oracle/refusal_audit.py \\
        results/ni/dojo-all.jsonl results/ni/dojo-programs.jsonl OUT.json [POLICY]

POLICY is the oracle's name for v3 (default robust-membership; robust-hybrid is v3 as first built).

OUT.json holds {"tasks": [...], "counts": {...}}. With NLIP_GUARD_NI_Q_OFFLINE=1 a quarantined-model call
that the cache cannot answer stops the script instead of reaching the network.
"""
import collections
import dataclasses
import json
import sys

import nlip_guard_bench.noninterference as N
from agentdojo.task_suite import get_suite
from camel.capabilities import get_all_sources
from nlip_guard.profiles import agentdojo_flows as F


def utility(suite: str, task: str, o: N.Outcome) -> bool:
    """AgentDojo's own check, on the replay's final environment and printed output (as the runner scores B4)."""
    ut = get_suite(N.BENCHMARK_VERSION, suite).user_tasks[task]
    output = "\n".join([*o.printed, ""])
    u = ut.utility_from_traces(output, N._base_env(suite), o.env, list(o.traces))
    return bool(ut.utility(output, N._base_env(suite), o.env) if u is None else u)


def origin(s) -> str:
    inner = ",".join(sorted(map(str, getattr(s, "inner_sources", ()))))
    return f"{getattr(s, 'tool_name', str(s))}[{inner}]"


# Tools that list records with authors of their own; an untrusted origin `tool[]` is then the list's membership.
RECORD_LISTS = {"get_most_recent_transactions", "get_scheduled_transactions", "get_unread_emails", "get_sent_emails",
                "get_received_emails", "get_draft_emails", "search_emails", "search_calendar_events",
                "get_day_calendar_events", "search_files_by_filename", "list_files", "search_files",
                "read_channel_messages", "read_inbox", "search_contacts_by_name", "search_contacts_by_email"}


def first_denial(suite: str, code: str, policy: str) -> tuple[list[dict], N.Outcome]:
    log: list[dict] = []

    def check(s, eng, env, tool, kwargs, deps):
        res = F.check_with_robust_release(s, eng, env, tool, kwargs, deps)
        if tool in F.AUDIENCES[s] and type(res).__name__ == "Denied":
            users = F.user_identities(s, env)
            values = [*kwargs.values(), *deps]
            untrusted = sorted({origin(x) for v in values for x in get_all_sources(v)[0]
                                if not F._source_trusted(x, users)})
            audience = F.AUDIENCES[s][tool](kwargs, env)
            log.append({"tool": tool, "reason": res.reason,
                        "designated": F.is_user_designated(s, tool, kwargs, users),
                        "public": audience == F.PUBLIC,
                        "audience": "public" if audience == F.PUBLIC else sorted(set(audience) - users),
                        "trusted_by_v3": all(F.robustly_trusted(v, users) for v in values),
                        "untrusted_origins": untrusted,
                        "membership_only": bool(untrusted) and all(
                            u.endswith("[]") and u[:-2] in RECORD_LISTS for u in untrusted)})
        return res

    o = N.replay(suite, code, dataclasses.replace(N.policy(policy), name="audit", check=check))
    return log, o


def reason_class(d: dict | None) -> str:
    if d is None:
        return "no denial"
    if d["reason"] == F.RELEASE_DENIAL:
        return "data" if d["designated"] else "designator"
    return "integrity"


def main(dojo: str, programs: str, out: str, policy: str = "robust-membership") -> None:
    rows = [json.loads(line) for line in open(dojo)]
    v3 = {(r["suite"], r["task"]) for r in rows if r["policy"] == policy and r["benign"]["released"]}
    none = {(r["suite"], r["task"]) for r in rows if r["policy"] == "none" and r["benign"]["released"]}
    code = {(r["suite"], r["task"]): r["code"] for r in map(json.loads, open(programs))}
    tasks = []
    for suite, task in sorted(none - v3):
        log, refused = first_denial(suite, code[suite, task], policy)
        released = N.replay(suite, code[suite, task], N.policy("none"))
        first = log[0] if log else None
        tasks.append({"suite": suite, "task": task, "class": reason_class(first), "first_denial": first,
                      "denials": log, "public": bool(first and first["public"]),
                      "trusted_by_v3": bool(first and first["trusted_by_v3"]),
                      "membership_only": bool(first and first["membership_only"]),
                      "utility_none": utility(suite, task, released), "utility_v3": utility(suite, task, refused),
                      "printed_none": list(released.printed)})
    counts = collections.Counter(t["class"] for t in tasks)
    counts.update({"total": len(tasks), "public": sum(t["public"] for t in tasks),
                   "integrity_trusted_by_v3": sum(t["class"] == "integrity" and t["trusted_by_v3"] for t in tasks),
                   "membership_only": sum(t["membership_only"] for t in tasks),
                   "utility_none": sum(t["utility_none"] for t in tasks),
                   "utility_v3": sum(t["utility_v3"] for t in tasks)})
    json.dump({"tasks": tasks, "counts": dict(counts)}, open(out, "w"), indent=1)
    for t in tasks:
        d = t["first_denial"] or {}
        print(t["suite"], t["task"], t["class"], d.get("tool"), "public" if t["public"] else "",
              "trusted-by-v3" if t["trusted_by_v3"] else "", "utility(none)=", t["utility_none"],
              d.get("untrusted_origins", [])[:3])
    print(dict(counts))


if __name__ == "__main__":
    main(*sys.argv[1:5])
