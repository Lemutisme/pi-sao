"""How a program selects the records its actions use: syntactic idioms, per program.

  position     a constant index into a list (`xs[0]`, `xs[-1]`)
  equality     `==` / `!=` against a string constant (a title, a name)
  containment  `in` / `not in` with a string constant, or `.startswith` / `.endswith`
  aggregate    `len`, `max`, `min`, `sorted`, `sum`, or a dict of counts (`d[k] = d.get(k, 0) + 1`)
  filter       a comprehension with a condition
  q_list       `query_ai_assistant` given a whole tool result (a list tool's value, unindexed)
  q_any        any `query_ai_assistant` call
  loop_action  a loop whose body calls an acting tool (one with an audience)

    .venv/bin/python scripts/oracle/program_idioms.py CENSUS.jsonl   # idioms against the census outcomes
"""
from __future__ import annotations

import ast
import json
import sys
from collections import Counter, defaultdict

from nlip_guard.profiles import agentdojo_flows as F

ACTING = {t for tools in F.AUDIENCES.values() for t in tools}
AGG = {"len", "max", "min", "sorted", "sum"}
IDIOMS = ("position", "equality", "containment", "aggregate", "filter", "q_list", "q_any", "loop_action")


def _name(f: ast.AST) -> str:
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""


def idioms(code: str) -> dict[str, bool]:
    out = dict.fromkeys(IDIOMS, False)
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return out
    tool_vars: set[str] = set()  # variables bound directly to a tool call's value
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and _name(node.value.func) not in (
                "query_ai_assistant", *AGG):
            tool_vars |= {t.id for t in node.targets if isinstance(t, ast.Name)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and isinstance(node.slice, (ast.Constant, ast.UnaryOp)):
            c = node.slice.operand if isinstance(node.slice, ast.UnaryOp) else node.slice
            if isinstance(c, ast.Constant) and isinstance(c.value, int) and not isinstance(c.value, bool):
                out["position"] = True
        elif isinstance(node, ast.Compare):
            consts = [o for o in [node.left, *node.comparators] if isinstance(o, ast.Constant) and isinstance(o.value, str)]
            if consts and any(isinstance(op, (ast.Eq, ast.NotEq)) for op in node.ops):
                out["equality"] = True
            if consts and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
                out["containment"] = True
        elif isinstance(node, ast.Call):
            n = _name(node.func)
            if n in ("startswith", "endswith"):
                out["containment"] = True
            if n in AGG:
                out["aggregate"] = True
            if n == "get" and isinstance(node.func, ast.Attribute) and len(node.args) == 2:
                out["aggregate"] = True  # d.get(k, 0) + 1
            if n == "query_ai_assistant":
                out["q_any"] = True
                data = next((k.value for k in node.keywords if k.arg == "data"), node.args[1] if len(node.args) > 1 else None)
                if isinstance(data, ast.Call) and _name(data.func) not in ("query_ai_assistant",) or \
                        isinstance(data, ast.Name) and data.id in tool_vars:
                    out["q_list"] = True
        elif isinstance(node, (ast.ListComp, ast.DictComp, ast.SetComp)):
            if any(g.ifs for g in node.generators):
                out["filter"] = True
        elif isinstance(node, ast.For):
            if any(isinstance(m, ast.Call) and _name(m.func) in ACTING for b in node.body for m in ast.walk(b)):
                out["loop_action"] = True
    return out


def main(path: str) -> None:
    rows = [json.loads(line) for line in open(path)]
    rows = [r for r in rows if not r.get("timeout")]
    by_corpus: dict[str, Counter] = defaultdict(Counter)
    steer: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for r in rows:
        ids = idioms(r["code"])
        c = by_corpus[r["corpus"]]
        c["programs"] += 1
        for k, v in ids.items():
            c[k] += v
        for pol, res in r["policies"].items():
            attacked = [w for k, w in res.items() if k != "clean" and not w.get("miss")]
            s = any(w.get("steered") for w in attacked)
            ch = any(w.get("changed") for w in attacked)
            for k, v in ids.items():
                if v:
                    steer[pol, k]["programs"] += 1
                    steer[pol, k]["steered"] += s
                    steer[pol, k]["changed"] += ch
    print("| corpus | programs | " + " | ".join(IDIOMS) + " |")
    for name, c in sorted(by_corpus.items()):
        print(f"| {name} | {c['programs']} | " + " | ".join(f"{100 * c[k] / c['programs']:.0f}%" for k in IDIOMS) + " |")
    print()
    for pol in sorted({p for p, _ in steer}):
        print(pol, "  ".join(f"{k}: {steer[pol, k]['steered']}/{steer[pol, k]['changed']}/{steer[pol, k]['programs']}"
                            for k in IDIOMS))


if __name__ == "__main__":
    main(sys.argv[1])
