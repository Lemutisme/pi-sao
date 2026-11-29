"""Every program of a small family, not a sample: the small-scope check of the core calculus.

The counterexamples of docs/theory/robust-release.md are short. Each computes a value whose label the attacker or
a private choice decides, acts on it under a gate or a branch, and then acts toward the observer. This script
enumerates every program of those shapes over a fixed vocabulary that contains each source of a label:

  strings     a constant; the subject of the attacker's public page, of the newest email, of the user's first sent
              email, of the attacker's and of the third party's first email (each guarded by its list being
              non-empty); a variable; an action's result
  conditions  the attacker's page exists; the attacker emailed the user; the user sent more than one email; the
              third party emailed the user; the newest email is the attacker's; the variable equals a constant;
              an action's result; and the negation of each
  statements  an action to the attacker, the third party, the other correspondent, or the user, or a post to the
              group, of any string, with or without a bound result; an assignment of any string, a conditional
              expression of two of them, or the quarantined model's answer; a branch on any condition over one
              statement; a loop over the inbox, the sent folder, or the web, or a selection of the attacker's
              emails, over one statement on the element

and applies calculus.lemmas to each program in the selected universe: event prefixes and completion status over
all runs, and projected states, releases and placement on completing runs.

    python scripts/theory/exhaustive.py --family three --jobs 48 --out results/theory/exhaustive-three.json
"""
from __future__ import annotations

import argparse
import collections
import itertools
import json
import multiprocessing as mp
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import calculus as C  # noqa: E402

A, O, P, U = C.A, C.O, C.P, C.U


def guarded(lst):
    return ("ife", ("gt", ("len", lst), 0), ("f", ("idx", lst, 0), "subj"), ("c", "none"))


def part(who):
    return ("comp", "m", ("list", "inbox"), ("eq", ("f", ("v", "m"), "author"), ("c", who)), ("v", "m"))


STRINGS = [("c", "x"), guarded(("list", "web")), ("ife", ("gt", ("len", ("list", "inbox")), 0),
                                                     ("f", ("idx", ("list", "inbox"), -1), "subj"), ("c", "none")),
           guarded(("list", "sent")), guarded(part(A)), guarded(part(P))]
VARIABLE, RESULT = ("v", "y"), ("v", "r")
CONDITIONS = [("gt", ("len", ("list", "web")), 0), ("gt", ("len", part(A)), 0), ("gt", ("len", ("list", "sent")), 1),
              ("gt", ("len", part(P)), 0), ("eq", ("f", ("idx", ("list", "recent"), 0), "author"), ("c", A)),
              ("eq", VARIABLE, ("c", "x")), RESULT]
CONDITIONS += [("not", c) for c in CONDITIONS]
RECIPIENTS = [("c", A), ("c", O), ("c", P), ("c", U)]


def actions(strings, results=True):
    out = []
    for s in strings:
        for to in RECIPIENTS:
            out += [("act", to, s)] + ([("act", to, s, "r")] if results else [])
        out += [("post", s)] + ([("post", s, "r")] if results else [])
    return out


def assignments(strings):
    out = [("asg", "y", s) for s in strings]
    out += [("asg", "y", ("ife", c, s1, s2)) for c in CONDITIONS[:5] for s1, s2 in itertools.combinations(strings, 2)]
    out += [("q", "y", s) for s in strings]
    return out


def loops():
    out = []
    for coll in ("inbox", "sent", "web"):
        lst = ("list", coll)
        out += [("for", "e", lst, [("act", ("c", A), ("f", ("v", "e"), "subj"))]),
                ("for", "e", lst, [("asg", "y", ("f", ("v", "e"), "subj"))]),
                ("for", "e", lst, [("if", ("eq", ("f", ("v", "e"), "author"), ("c", A)),
                                    [("act", ("c", A), ("c", "y"))], [])])]
    out += [("sel", "e", ("list", "inbox"), A, [("act", ("c", A), ("c", "y"))]),
            ("sel", "e", ("list", "inbox"), A, [("act", ("c", A), ("f", ("v", "e"), "subj"))])]
    return out


def family(name: str):
    """The programs of a family, without duplicates. `three`: a statement computing a value, a statement acting on
    it under a branch (or not), and an action; `pairs`: any two statements, compound or not."""
    strings = STRINGS + [VARIABLE, RESULT]
    simple_acts = actions(strings, results=False)
    first = assignments(STRINGS) + actions(STRINGS)  # an action here may bind the result the others read
    middle = simple_acts + [("if", c, [s], []) for c in CONDITIONS for s in simple_acts] + loops()
    last = [("act", to, s) for to in (("c", A), ("c", O)) for s in (("c", "x"), VARIABLE)]  # toward an observer
    if name == "three":
        return [[a, b, c] for a in first for b in middle for c in last]
    if name == "pairs":
        stmts = first + middle
        return [[a, b] for a in stmts for b in stmts]
    raise ValueError(name)


RULES: list = []


def _job(args):
    i, prog = args
    out = {}
    for rule in RULES:
        found = C.lemmas(prog, rule, first=True)
        out[rule.name] = sorted(k for k, v in found.items() if v)
    return i, out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", default="three", choices=["three", "pairs"])
    ap.add_argument("--universe", type=int, default=1)
    ap.add_argument("--rules", default="audience (11-27),full")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0, help="check only the first N programs (a smoke test)")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    C.universe(a.universe)
    global RULES
    RULES = [r for r in C.RULES + C.VARIANTS if r.name in a.rules.split(",")]
    progs = family(a.family)
    if a.limit:
        progs = progs[:a.limit]
    print(f"family {a.family}: {len(progs)} programs, universe {a.universe}, rules {[r.name for r in RULES]}",
          flush=True)
    tally: dict[str, collections.Counter] = {r.name: collections.Counter() for r in RULES}
    examples: dict[str, list] = collections.defaultdict(list)
    with mp.get_context("fork").Pool(a.jobs) as pool:
        for n, (i, res) in enumerate(pool.imap_unordered(_job, list(enumerate(progs)), chunksize=64)):
            for name, facts in res.items():
                tally[name]["any"] += bool(facts)
                for f in facts:
                    tally[name][f] += 1
                if facts and len(examples[name]) < 10:
                    examples[name].append({"facts": facts, "program": repr(progs[i])})
            if n and n % 50000 == 0:
                print(f"  {n} done: " + "; ".join(f"{k}: {v['any']}" for k, v in tally.items()), flush=True)
    for name, t in tally.items():
        print(f"  {name:28s} programs violating something {t['any']:7d}  " +
              " ".join(f"{k}={v}" for k, v in sorted(t.items()) if k != "any"))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps({"family": a.family, "universe": a.universe, "programs": len(progs),
                                     "worlds": len(C.WORLDS), "attacks": len(C.ATTACKS) - 1,
                                     "strings": len(STRINGS) + 2, "conditions": len(CONDITIONS),
                                     "facts": {k: dict(v) for k, v in tally.items()},
                                     "examples": examples}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
