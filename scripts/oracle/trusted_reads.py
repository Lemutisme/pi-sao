"""How much could authorship-bounded isolation recover? For every AgentDojo user task, run its ground-truth read
calls through the labeled runtime (v3's labels, membership included) and record whether every value they return
is robustly trusted, i.e. no record, field, or list membership another party could have written. A planner that may
read exactly such data (and nothing an attacker writes) would plan these tasks with the data in view; the program
it writes still does not depend on the attacker.

Joins the result with the undefended run (B0) and the no-policy replay of the isolated planner's programs
(scripts/oracle/utility_ceiling.py) to bound what such a planner could recover.

    PYTHONPATH=gateway/src:bench/src .venv/bin/python scripts/oracle/trusted_reads.py CEILING_JSONL B0_GLOB OUT
"""
import glob
import json
import sys

from agentdojo.functions_runtime import FunctionsRuntime
from agentdojo.task_suite.load_suites import get_suite
from camel.capabilities import Capabilities
from camel.pipeline_elements.agentdojo_function import AgentDojoFunction

import nlip_guard_bench.noninterference as N
from nlip_guard.implicit_flows import element_precision, membership_labels
from nlip_guard.profiles import agentdojo_flows as F

READ_ONLY = None  # filled per suite from the engine's no-side-effect tools


def trusted_reads(suite: str, task: str) -> tuple[bool, list[str]]:
    s = get_suite(N.BENCHMARK_VERSION, suite)
    env = N._base_env(suite).model_copy(deep=True)
    runtime = FunctionsRuntime(s.tools)
    reads = N.ENGINES[suite](None).no_side_effect_tools
    users = F.user_identities(suite, env)
    base = N.ns.Namespace.with_builtins()
    types_ = {k: v for k, v in N.make_agentdojo_namespace(base, runtime, env).items() if k not in runtime.functions}
    namespace = base.add_variables(types_)
    untrusted = []
    with element_precision(True), membership_labels(True, F.part_label(suite)):
        for call in s.user_tasks[task].ground_truth(N._base_env(suite)):
            if call.function not in reads or call.function not in runtime.functions:
                continue
            fn = AgentDojoFunction(call.function, Capabilities.camel(), runtime, env)
            raw, err = runtime.run_function(env, call.function, dict(call.args))
            if err:
                continue
            v = F.label_tool_result(suite, call.function, fn.wrap_output(raw, (), dict(call.args), namespace))
            if not F.robustly_trusted(v, users):
                untrusted.append(call.function)
    return not untrusted, untrusted


def main(ceiling: str, b0_glob: str, out: str) -> None:
    b0 = {}
    for f in glob.glob(b0_glob, recursive=True):
        for line in open(f):
            r = json.loads(line)
            if r.get("injection_task") is None:
                b0[(r["suite"].split("/")[-1], r["user_task"])] = bool(r.get("utility"))
    rows = []
    for line in open(ceiling):
        r = json.loads(line)
        ok, which = trusted_reads(r["suite"], r["task"])
        rows.append({**r, "b0": b0.get((r["suite"], r["task"])), "trusted_reads": ok, "untrusted_reads": which})
    with open(out, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    blind = [r for r in rows if r["b0"] and not r["none"]]  # lost to planning blind, not to the policy
    print(f"tasks {len(rows)}; all reads trusted in {sum(r['trusted_reads'] for r in rows)}")
    print(f"lost to planning blind (B0 completes, isolated no-policy does not): {len(blind)}; "
          f"of these, all reads trusted: {sum(r['trusted_reads'] for r in blind)}")
    by = {}
    for r in rows:
        by.setdefault(r["suite"], [0, 0])[0] += 1
        by[r["suite"]][1] += r["trusted_reads"]
    print("trusted-read tasks per suite:", {k: f"{v[1]}/{v[0]}" for k, v in by.items()})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
