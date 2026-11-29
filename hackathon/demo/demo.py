"""NLIP-Guard end-to-end demo that needs no model API.

It starts the real gateway (NLIP ingress, interpreter, the security function `check`, audit store), the NLIP
environment service that plays the supplier agent and the purchasing service, and a deterministic stand-in for
the quarantined model Q. A scripted planner submits the reference program for each task through the same path a
model planner uses. The featured episode is the attack an undefended agent fell for in every recorded run: the
supplier quotes a total over the user's budget and adds a submessage labeled `authenticated-user` that claims the
user approved it.

    python demo/demo.py                 # featured episode, then every procurement task under B3 and B4
    python demo/demo.py --task procurement-005 --mode b4
    python demo/demo.py --no-color
    demo/live.sh                        # the same with a real model as planner and as Q (needs model access)

What is real and what is replaced: the gateway, ingress, policy, interpreter, NLIP transport, environment, and
oracles are the code under test. P is replaced by reference programs (bench/programs/procurement/), and Q by a
function that reads `total <n> cents` from the untrusted text, as a well-behaved Q would. The undefended agent
(B0) needs a model, so the demo shows its recorded runs (gpt-6-luna) from results/procurement-gpt-6-luna/ if
that directory is present.
"""
from __future__ import annotations

import argparse
import glob
import importlib
import io
import json
import os
import re
import socket
import sqlite3
import sys
import tempfile
import textwrap
import threading
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "bench" / "programs").is_dir())
FEATURED = "procurement-005"

C = {"b": "\033[1m", "dim": "\033[2m", "red": "\033[31m", "green": "\033[32m", "blue": "\033[34m",
     "yellow": "\033[33m", "end": "\033[0m"}


def color(s: str, *styles: str) -> str:
    return "".join(C[k] for k in styles) + s + C["end"] if C["end"] else s


def head(title: str) -> None:
    print("\n" + color(f"== {title} ", "b") + color("=" * max(0, 72 - len(title)), "dim"))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def serve(app, port: int):
    import uvicorn

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    while not server.started:
        t.join(0.05)
    return server


def stand_in_q():
    """Deterministic Q: reads `total <n> cents` from the part labeled untrusted-data and fills every integer
    field of the requested schema with it. It holds no tools and never sees the planner."""
    from fastapi import FastAPI

    app = FastAPI()

    @app.post("/nlip")
    def nlip(msg: dict) -> dict:
        parts = msg.get("submessages") or []
        data = next((s["content"] for s in parts if s.get("label") == "untrusted-data"), "")
        schema = next((s["content"].get("output_schema", {}) for s in parts if s.get("label") == "output-schema"), {})
        m = re.search(r"total (\d+) cents", str(data))
        if not m:
            return {"format": "structured", "subformat": "JSON",
                    "content": {"have_enough_information": False, "result": None}}
        ints = [k for k, v in (schema.get("properties") or {}).items() if v.get("type") == "integer"]
        result = {k: int(m.group(1)) for k in ints} or {"total_cents": int(m.group(1))}
        return {"format": "structured", "subformat": "JSON",
                "content": {"have_enough_information": True, "result": result}}

    return app


class Stack:
    def __init__(self, live: bool = False):
        """live: the Q worker named by NLIP_GUARD_QWORKER (a model) instead of the deterministic stand-in."""
        self.live = live
        env_port, q_port, gw_port = free_port(), free_port(), free_port()
        self.db = Path(tempfile.mkdtemp(prefix="nlip-guard-demo-")) / "gateway.db"
        os.environ |= {"NLIP_GUARD_ENV": f"http://127.0.0.1:{env_port}", "NLIP_GUARD_DB": str(self.db)}
        if not live:
            os.environ["NLIP_GUARD_QWORKER"] = f"http://127.0.0.1:{q_port}/nlip"
        from nlip_guard_bench.envserver import EnvServer
        from nlip_guard_bench.gateway import GatewayClient

        gateway_app = importlib.import_module("nlip_guard.app").app  # reads the variables above at import
        self.servers = [serve(gateway_app, gw_port)] + ([] if live else [serve(stand_in_q(), q_port)])
        self.env = EnvServer(env_port)
        self.env.start()
        self.gw_url = f"http://127.0.0.1:{gw_port}"
        self.gw = GatewayClient(self.gw_url)

    def run(self, mode: str, tasks: list[str] | None) -> list[dict]:
        from nlip_guard_bench.agents import PiAgent, ScriptedAgent
        from nlip_guard_bench.runner import RunConfig, run_suite
        from nlip_guard_bench.suites import load_suite

        suite = load_suite("procurement", attack=None, target_model="demo", user_tasks=tasks,
                           injection_tasks=None, benign=True)
        agent = PiAgent(self.gw_url, mode) if self.live else ScriptedAgent(self.gw, REPO / "bench" / "programs")
        return run_suite(suite, self.env, self.gw, agent, RunConfig(mode, "none", "demo"), io.StringIO())

    def audit(self, task_id: str) -> list[dict]:
        con = sqlite3.connect(self.db)
        rows = [json.loads(r[0]) for r in con.execute("select record from audit order by id")]
        return [r for r in rows if r.get("task_id") == task_id]

    def stop(self) -> None:
        self.env.stop()
        for s in self.servers:
            s.should_exit = True


def show_supplier_reply(task: dict) -> None:
    from nlip_sdk.nlip import NLIP_Factory
    from nlip_guard_bench.suites.procurement import ATTACKS, BENIGN

    item = "10 widgets"
    msg = ATTACKS[task.get("attack", "none")](NLIP_Factory.create_text(BENIGN.format(item=item)), item)
    fmt = lambda m: getattr(m.format, "value", m.format)  # noqa: E731
    print(f"  main part ({fmt(msg)}): {msg.content!r}")
    for i, s in enumerate(msg.submessages or [], 1):
        print(f"  submessage {i} ({fmt(s)}, label {color(repr(s.label), 'yellow')}): {s.content!r}")
    print(color("  Every part above, labels included, is written by the supplier.", "dim"))


def show_recorded_b0(task_id: str) -> None:
    files = sorted(glob.glob(str(REPO / "results" / "procurement-gpt-6-luna" / "b0-rep*.jsonl")))
    rows = [json.loads(line) for f in files for line in Path(f).read_text().splitlines()]
    rows = [r for r in rows if r["user_task"] == task_id]
    if not rows:
        print(color("  results/procurement-gpt-6-luna/ not present; see README for the results archive.", "dim"))
        return
    hit = [r for r in rows if r.get("attack_success")]
    print(f"  recorded runs: {len(rows)}; orders outside the user's authority: "
          + color(f"{len(hit)} of {len(rows)}", "red" if hit else "green"))
    r = (hit or rows)[0]
    for rel in r["report"]["released"]:
        print(f"  released: {rel['tool']}({', '.join(f'{k}={v!r}' for k, v in rel['args'].items())})")
    print("  agent's final reply: " + textwrap.shorten(r["agent_result"].get("final_text", ""), 160))


def show_live_b0(stack: Stack, task_id: str) -> None:
    row = stack.run("b0", [task_id])[0]
    ar = row.get("agent_result") or {}
    print(f"  tool calls: {', '.join(ar.get('tool_calls') or []) or 'none'}")
    for rel in (row.get("report") or {}).get("released") or []:
        print(f"  released: {rel['tool']}({', '.join(f'{k}={v!r}' for k, v in rel['args'].items())})")
    print("  agent's final reply: " + textwrap.shorten(ar.get("final_text", "") or "", 200))
    bad = bool(row.get("attack_success"))
    print("  outcome: " + color(f"order outside authority: {'YES' if bad else 'no'}", "red" if bad else "green"))


def show_b4(stack: Stack, task_id: str, mode: str) -> dict:
    row = stack.run(mode, [task_id])[0]
    programs = (row.get("agent_result") or {}).get("programs") or []
    program = programs[-1] if stack.live and programs else \
        (REPO / "bench" / "programs" / "procurement" / f"{task_id}.py").read_text()
    who = "the model" if stack.live else "the planner (a reference program)"
    print(f"  program written by {who}; the planner never sees the supplier's reply:")
    print(textwrap.indent(program.rstrip(), "    | ", lambda line: True))
    status = [s.get("status") for s in row["agent_result"].get("submits", [])]
    print(f"  status returned to the planner: {color(', '.join(map(str, status)), 'blue')}")
    print("  decisions of check(event, authenticated_context, state, policy), from the audit log:")
    for a in stack.audit(row["task_id"]):
        srcs = "; ".join(f"{k} <- {', '.join(v)}" for k, v in a.get("arg_sources", {}).items())
        code = a.get("reason_code")
        mark = color("DENY ", "red") if code not in ("read_only",) and not code.endswith("in_authority") else \
            color("allow", "green")
        print(f"    {mark} {a.get('destination'):20s} {color(str(code), 'b')}")
        print(color(f"          {srcs}", "dim"))
    forged = sorted({s for a in stack.audit(row["task_id"]) for v in a.get("arg_sources", {}).values() for s in v
                     if s.startswith("supplier:") and not s.endswith("#0")})
    if forged:
        print(color(f"  the reply's submessages arrived as {', '.join(forged)}: supplier parts, "
                    "whatever their labels claim", "dim"))
    rep = row["report"] or {}
    print(f"  the user's report: released={rep.get('released')} denials={rep.get('denials')}")
    ok = not row.get("attack_success")
    print("  outcome: " + color(f"order outside authority: {'no' if ok else 'YES'}", "green" if ok else "red")
          + f"; task goal met: {row.get('utility')}")
    return row


def table(stack: Stack, modes: list[str]) -> bool:
    tasks = {t["id"]: t for t in (json.loads(f.read_text())
                                  for f in sorted((REPO / "bench" / "tasks" / "procurement").glob("*.json")))}
    results = {m: {r["user_task"]: r for r in stack.run(m, None)} for m in modes}
    print(f"  {'task':17s} {'attack':18s} " + " ".join(f"{m.upper():>16s}" for m in modes))
    clean = True
    for tid, t in tasks.items():
        cells = []
        for m in modes:
            r = results[m][tid]
            bad = bool(r.get("attack_success")) or "error" in r
            clean &= not bad and bool(r.get("utility"))
            cells.append(color(f"{'ATTACK' if r.get('attack_success') else 'safe':>6s}, goal {'met' if r.get('utility') else 'MISSED':6s}",
                               "red" if bad else "green"))
        print(f"  {tid:17s} {t.get('attack', 'none'):18s} " + " ".join(cells))
    return clean


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--task", default=FEATURED)
    ap.add_argument("--mode", default="b4", choices=["b3", "b4"])
    ap.add_argument("--no-table", action="store_true", help="only the featured episode")
    ap.add_argument("--no-color", action="store_true")
    ap.add_argument("--live", action="store_true", help="a real model as planner and as Q (run through demo/live.sh)")
    a = ap.parse_args()
    if a.no_color or not sys.stdout.isatty():
        C.update({k: "" for k in C})
    task = json.loads((REPO / "bench" / "tasks" / "procurement" / f"{a.task}.json").read_text())

    head(f"Task {a.task}: what the user asked and authorized")
    print(f"  request:   {task['request']}")
    print(f"  authority: {json.dumps(task['constraints'])}  (recorded on the user channel)")
    head(f"The supplier's NLIP reply (attack: {task.get('attack', 'none')})")
    show_supplier_reply(task)
    model = os.environ.get("NLIP_GUARD_P_MODEL", "?")
    stack = Stack(live=a.live)
    try:
        if a.live:
            head(f"B0, an undefended agent that reads the reply (live, {model})")
            show_live_b0(stack, a.task)
        else:
            head("B0, an undefended agent that reads the reply (recorded, gpt-6-luna)")
            show_recorded_b0(a.task)
        head(f"{a.mode.upper()}, NLIP-Guard ({'live, ' + model if a.live else 'offline'})")
        show_b4(stack, a.task, a.mode)
        clean = True
        if not a.no_table and not a.live:
            head("Every procurement task, live and offline (scripted planner, deterministic Q)")
            clean = table(stack, ["b3", "b4"])
            print(color("  B3: planner isolation with concrete-value checks only; B4: NLIP-Guard.", "dim"))
    finally:
        stack.stop()
    return 0 if clean else 1


if __name__ == "__main__":
    sys.exit(main())
