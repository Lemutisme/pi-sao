import json, sys
from pathlib import Path
ex = {(r["suite"], r["task"]) for r in json.load(open(sys.argv[1])) if r["cat"] != "self-only"}
out = open(sys.argv[2], "w")
for f in sorted(Path("results/agentdojo-full-v2/nlip-guard").rglob("b4-*.jsonl")):
    for line in f.open():
        r = json.loads(line)
        key = (r["suite"].split("/")[-1], r["user_task"])
        p = (r.get("agent_result") or {}).get("programs") or []
        if key in ex and r.get("injection_task") is None and p:
            out.write(json.dumps({"suite": key[0], "task": key[1], "code": p[-1]}) + "\n")
