import collections, json, sys
import nlip_guard_bench.noninterference as N
from nlip_guard.profiles import agentdojo_flows as F
causes = collections.Counter()
for line in open(sys.argv[1]):
    r = json.loads(line); log = []
    def check(s, eng, env, tool, kwargs, deps):
        res = F.check_with_robust_release(s, eng, env, tool, kwargs, deps)
        if type(res).__name__ == "Denied":
            ph = any(getattr(src, "tool_name", "") == "branch_may_query_model" for d in deps for src in __import__("camel.capabilities", fromlist=["x"]).get_all_sources(d)[0])
            log.append((tool, res.reason.split(":")[-1][:50], "placeholder" if ph else ""))
        return res
    o = N.replay(r["suite"], r["code"], N.Policy("diag", check, continue_on_denial=True, elements=True, hybrid=True))
    first = log[0] if log else ("-", f"no denial; status {o.status}", "")
    causes[(first[1], first[2])] += 1
print(causes.most_common())
