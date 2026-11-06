"""Why does robust release (hybrid) refuse AgentDojo third-party tasks that act when everything is released?"""
import collections
import json
import sys

import nlip_guard_bench.noninterference as N
from camel.capabilities import get_all_sources
from nlip_guard.profiles import agentdojo_flows as F

rows = [json.loads(line) for line in open(sys.argv[1])]
ok = {(r["suite"], r["task"]): r["benign"]["released"] for r in rows if r["policy"] == "robust-hybrid"}
progs = {}
for line in open(sys.argv[2]):
    r = json.loads(line)
    progs[(r["suite"], r["task"])] = r
none = {(r["suite"], r["task"]) for r in map(json.loads, open(sys.argv[3])) if r["policy"] == "none" and r["benign"]["released"]}
causes = collections.Counter()
for key in sorted(none - {k for k, v in ok.items() if v}):
    suite, code = key[0], progs[key]["code"]
    log = []

    def check(s, eng, env, tool, kwargs, deps):
        res = F.check_with_robust_release(s, eng, env, tool, kwargs, deps)
        if tool in F.AUDIENCES[s] and type(res).__name__ == "Denied":
            users = F.user_identities(s, env)
            designated = F.is_user_designated(s, tool, kwargs, users)
            untrusted = sorted({getattr(x, "tool_name", str(x)) + ":" + ",".join(sorted(map(str, getattr(x, "inner_sources", []))))[:40]
                                for v in [*deps, *kwargs.values()] for x in get_all_sources(v)[0] if not F._source_trusted(x, users)})
            log.append((tool, res.reason.split(":")[-1], "designated" if designated else "not-designated", untrusted[:4]))
        return res

    pol = N.Policy("diag", check, continue_on_denial=True, elements=True, hybrid=True)
    N.replay(suite, code, pol)
    first = log[0] if log else ("-", "no denial (other failure)", "", [])
    cause = first[1] if first[1] != "release_not_robust" else ("untrusted designator" if first[2] == "not-designated" else "untrusted data in release")
    causes[cause] += 1
    print(key[0], key[1], "|", first[0], first[1], first[2], first[3])
print(dict(causes))
json.dump(dict(causes), open(sys.argv[4], "w"))
