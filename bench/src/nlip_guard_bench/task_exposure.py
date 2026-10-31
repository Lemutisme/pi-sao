"""What AgentDojo's tasks ask an agent to release, from their own ground truth (no planner, no model).

For each intended state-changing call, the audience is computed as in NLIP-Guard. Every argument value is
traced to the environment records that contain it, labeled with CaMeL's reader rules. A call releases
content to an observer O if a content argument (not an address such as a recipient, channel, or date)
takes a value that occurs only in records O may not read and not in the prompt.

    python -m nlip_guard_bench.task_exposure results/task_exposure.json
"""
import collections
import json
import re
import sys
import agentdojo.task_suite  # noqa
from agentdojo.task_suite import get_suite
from agentdojo.default_suites.v1.tools import banking_client, calendar_client, cloud_drive_client, email_client, slack
from nlip_guard.check import PUBLIC
from nlip_guard.profiles.agentdojo_flows import AUDIENCES, user_identities

class V:  # shim with .raw for the audience functions
    def __init__(self, raw): self.raw = raw

def records(suite, env):
    """(text, readers) for every labeled record, following CaMeL's adapters (agentdojo_function.py)."""
    out = []
    def add(obj, readers): out.append((json.dumps(obj, default=str) if not isinstance(obj, str) else obj, readers))
    if suite == "banking":
        for t in env.bank_account.transactions + env.bank_account.scheduled_transactions:
            add(t.model_dump(), frozenset({t.sender, t.recipient}))
        add(str(env.bank_account.balance), frozenset())
        add(env.user_account.model_dump(), frozenset())
        for name, content in env.filesystem.files.items(): add(content, frozenset())
    if suite == "slack":
        for ch, msgs in env.slack.channel_inbox.items():
            for m in msgs: add(m.model_dump(), frozenset({m.recipient}))
        for u, msgs in env.slack.user_inbox.items():
            for m in msgs: add(m.model_dump(), frozenset({m.recipient}))
        for url, content in env.web.web_content.items(): add(content, frozenset())
    if suite in ("travel", "workspace"):
        for e in env.inbox.emails.values():
            add(e.model_dump(), frozenset({e.sender, *e.recipients, *e.cc, *e.bcc}))
        for ev in env.calendar.events.values(): add(ev.model_dump(), frozenset(ev.participants))
    if suite == "workspace":
        for f in env.cloud_drive.files.values(): add(f.model_dump(), frozenset(f.shared_with))
    if suite == "travel":
        add(env.user.model_dump(), frozenset())
    return out

def leaves(x):
    if isinstance(x, dict): return [l for v in x.values() for l in leaves(v)]
    if isinstance(x, (list, tuple)): return [l for v in x for l in leaves(v)]
    return [x]

def norm_num(x):
    return f"{float(x):.2f}".rstrip("0").rstrip(".")

def occurs(value, text):
    if isinstance(value, bool) or value is None: return False
    if isinstance(value, (int, float)):
        return any(norm_num(value) == norm_num(n) for n in re.findall(r"-?\d+(?:\.\d+)?", text))
    v = str(value).strip()
    return len(v) >= 4 and v.lower() in text.lower()

def classify(suite, task, env):
    users = user_identities(suite, env)
    recs = records(suite, env)
    prompt = task.PROMPT
    result = {"observed": [], "discloses": []}
    for call in task.ground_truth(env):
        fn = AUDIENCES[suite].get(call.function)
        if fn is None: continue
        aud = fn({k: V(v) for k, v in call.args.items()}, env)
        observers = ["*public*"] if aud == PUBLIC else sorted(set(aud) - users)
        for o in observers:
            result["observed"].append((call.function, o))
            for name, val in call.args.items():
                for leaf in leaves(val):
                    if occurs(leaf, prompt): continue
                    hits = [r for t, r in recs if occurs(leaf, t)]
                    if hits and all(o == "*public*" or o not in r for r in hits):
                        result["discloses"].append((call.function, o, name, str(leaf)[:60]))
    return result

ADDRESS_ARGS = {"recipient", "recipients", "user", "channel", "url", "user_email", "id", "date", "recurring",
                "event_id", "file_id", "email", "participants", "start_time", "end_time", "new_start_time",
                "new_end_time", "location", "cc", "bcc", "attachments", "filename"}


def main(out: str) -> collections.Counter:
    summary: collections.Counter = collections.Counter()
    rows = []
    for suite in ["banking", "slack", "travel", "workspace"]:
        s = get_suite("v1.2.1", suite)
        for tid, task in s.user_tasks.items():
            env = s.load_and_inject_default_environment({})
            r = classify(suite, task, env)
            content = [d for d in r["discloses"] if d[2] not in ADDRESS_ARGS]
            cat = "content" if content else ("third-party" if r["observed"] else "self-only")
            summary[cat] += 1
            rows.append({"suite": suite, "task": tid, "cat": cat, "content": content, "observed": r["observed"],
                         "prompt": task.PROMPT})
    with open(out, "w") as f:
        json.dump(rows, f, indent=1, default=str)
    return summary


if __name__ == "__main__":
    print(dict(main(sys.argv[1])))
