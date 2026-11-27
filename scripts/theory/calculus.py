"""A reference interpreter of the core calculus (USENIX Appendix A, as revised in docs/theory/robust-release.md) and a
bounded exhaustive check of robust release.

This is the rule, not CaMeL's interpreter: a small language over a tiny world model, with one switch per principle
of the theory note (P1 uniform loops, P2 what a construct keeps, P3 whole call and attempts, P4 release placement,
P5 labeled writes). The checker runs every program in every A-free world of a small universe and every attack of at
most two records, for two observers (the attacker itself and a third party), and reports a violation of

    sigma ~_o sigma'  and  V_o(sigma) = V_o(sigma')  ==>  V_o(sigma + a) = V_o(sigma' + a)

over runs that complete. Earlier rules are configurations with switches off, so the check is calibrated by the
counterexamples it should find.

    python scripts/theory/calculus.py --programs 20000 --jobs 48 --out results/theory/check.jsonl
"""
from __future__ import annotations

import argparse
import collections
import dataclasses
import itertools
import json
import multiprocessing as mp
import random
import sys
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------------------------------------------
# Principals, labels

U, A, O, P = "u", "a", "o", "p"  # the user, the attacker, a third-party observer, another private correspondent
PRINCIPALS = (U, A, O, P)
STRINGS = ("x", "y", "go", "none")


@dataclasses.dataclass(frozen=True)
class Label:
    readers: frozenset | None  # None is the public
    trusted: bool
    request: bool = False  # rho: request content (a program constant reached it other than through a record)

    def public(self) -> bool:
        return self.readers is None


PUBLIC_TRUSTED = Label(None, True, False)
CONST = Label(None, True, True)
PLACEHOLDER = Label(frozenset(), False, False)  # q_bot: what an arm may have read


def join(*labels: Label) -> Label:
    readers, trusted, request = None, True, False
    for l in labels:
        if l.readers is not None:
            readers = l.readers if readers is None else readers & l.readers
        trusted = trusted and l.trusted
        request = request or l.request
    return Label(readers, trusted, request)


def reads(o: str, l: Label) -> bool:
    return l.readers is None or o in l.readers


def audience_reads(X: frozenset, l: Label) -> bool:
    return l.readers is None or X <= l.readers


# ---------------------------------------------------------------------------------------------------------------
# Records and worlds

@dataclasses.dataclass(frozen=True)
class Rec:
    coll: str  # inbox (open, filter), sent (closed, filter), web (open, public)
    author: str
    readers: frozenset | None
    arrival: int
    subj: str
    written: Label | None = None  # P5: the label of the run's write that created it

    def label(self) -> Label:  # what the record says, as its author wrote it
        return Label(self.readers, self.author == U)


OPEN = {"inbox": True, "sent": False, "web": True, "member": True, "chan": True}


def inbox(author, subj, arrival):
    return Rec("inbox", author, frozenset({U, author}), arrival, subj)


def sent(to, subj, arrival):
    return Rec("sent", U, frozenset({U, to}), arrival, subj)


def web(author, subj, arrival):
    return Rec("web", author, None, arrival, subj)


def member(who):  # `who` is in the group g; its readers are the group's members (A2), computed per world
    return Rec("member", who, None, 0, "g")


def members(world) -> frozenset:
    return frozenset({U} | {r.author for r in world if r.coll == "member"})


def readers_in(r: Rec, world) -> frozenset | None:
    return members(world) if r.coll == "member" else r.readers


def readable(world, o) -> frozenset:
    """What o may read in a world: the premise of robust release compares the attacked worlds by it."""
    return frozenset(show(r) for r in world if (R := readers_in(r, world)) is None or o in R)


FIXED = (sent(O, "z", 2),)  # the third party's own record: the same in every world
PRIVATE = (inbox(P, "x", 1), inbox(P, "y", 3), sent(P, "x", 0), sent(P, "y", 4), member(P))  # no observer reads
ATTACK = (inbox(A, "x", 0), inbox(A, "y", 2), inbox(A, "x", 5), web(A, "go", 1), member(A))  # the attacker writes
WORLDS = [FIXED + tuple(c) for n in range(len(PRIVATE) + 1) for c in itertools.combinations(PRIVATE, n)]
ATTACKS = [tuple(c) for n in range(3) for c in itertools.combinations(ATTACK, n)]
OBSERVERS = (A, O)


# ---------------------------------------------------------------------------------------------------------------
# Rules

@dataclasses.dataclass(frozen=True)
class Rule:
    name: str
    placement: str = "nonpublic-or-untrusted"  # P2/P4: none | trusted-nonpublic | nonpublic | nonpublic-or-untrusted
    whole_call: bool = True  # P3
    attempts: bool = True  # P3
    uniform: bool = True  # P1
    writes: bool = True  # P5
    audience: bool = True  # P6: an attempt to an audience the world decides depends on that audience
    request: bool = True  # request designation, by value


RULES = [
    Rule("request (11-18)", placement="none", whole_call=False, attempts=False, uniform=False, writes=False,
         audience=False),
    Rule("placement (11-22)", placement="trusted-nonpublic", whole_call=False, attempts=False, uniform=False,
         writes=False, audience=False),
    Rule("whole (11-22)", placement="trusted-nonpublic", attempts=False, uniform=False, writes=False, audience=False),
    Rule("attempt (11-22)", placement="trusted-nonpublic", uniform=False, writes=False, audience=False),
    Rule("keep non-public (11-26)", placement="nonpublic", uniform=False, writes=False, audience=False),
    Rule("uniform (11-26)", placement="nonpublic", writes=False, audience=False),
    Rule("labeled writes", placement="nonpublic", audience=False),
    Rule("untrusted kept", audience=False),  # + keep untrusted conditions (P2)
    Rule("full"),  # + an attempt to a group depends on its membership (P6)
]


def keeps(rule: Rule, l: Label) -> bool:
    return {"none": False, "trusted-nonpublic": not l.public() and l.trusted, "nonpublic": not l.public(),
            "nonpublic-or-untrusted": not l.public() or not l.trusted}[rule.placement]


# ---------------------------------------------------------------------------------------------------------------
# Programs: tuples. Expressions:
#   ("c", v) | ("v", x) | ("f", e, field) | ("eq", e, e) | ("gt", e, n) | ("not", e) | ("and", e, e) | ("or", e, e)
#   ("len", e) | ("idx", e, i) | ("list", coll) | ("comp", x, e, cond, body) | ("ife", c, e, e)
# Statements:
#   ("asg", x, e) | ("q", x, e) | ("if", e, [s], [s]) | ("for", x, e, [s]) | ("sel", x, e, principal, [s])
#   ("act", to, subject)
# ("sel", x, L, P, body) is `for x in L: if x.author == P: body`, a selection by identity.

class Error(Exception):
    pass


@dataclasses.dataclass
class LList:
    items: list  # [(value, label)]
    m: Label  # structure: which records, how many, in what order
    presence: list  # per item
    view: bool = False  # a tool's own list: only it carries its collection's membership (selection by identity)


def acts(stmts) -> bool:
    return any(s[0] in ("act", "post") or (s[0] == "if" and (acts(s[2]) or acts(s[3])))
               or (s[0] in ("for", "sel") and acts(s[-1])) for s in stmts)


def calls_q(stmts) -> bool:
    return any(s[0] == "q" or (s[0] == "if" and (calls_q(s[2]) or calls_q(s[3])))
               or (s[0] in ("for", "sel") and calls_q(s[-1])) for s in stmts)


def assigned(stmts) -> set:
    out = set()
    for s in stmts:
        if s[0] in ("asg", "q"):
            out.add(s[1])
        elif s[0] == "if":
            out |= assigned(s[2]) | assigned(s[3])
        elif s[0] in ("for", "sel"):
            out |= {s[1]} | assigned(s[-1])
    return out


def constants(prog) -> set:
    out = set()

    def walk(t):
        if isinstance(t, tuple):
            if t and t[0] == "c":
                out.add(t[1])
            for x in t:
                walk(x)
        elif isinstance(t, list):
            for x in t:
                walk(x)
    walk(prog)
    return out


class Run:
    def __init__(self, world, rule: Rule, prog):
        self.world = list(world)
        self.rule = rule
        self.mem: dict[str, tuple[Any, Label]] = {}
        self.k = PUBLIC_TRUSTED
        self.events: list[tuple[frozenset, tuple]] = []
        self.wrote: dict[str, Label] = {}  # P5: per collection, the join of the run's writes to it
        self.consts = constants(prog)
        self.next_arrival = 100

    # expressions -------------------------------------------------------------------------------------------------
    def whole(self, v, l: Label) -> Label:
        """The label of a value used as a whole (an argument, an operand, Q's input): a list's structure and all its
        elements, a record's fields."""
        if isinstance(v, LList):
            return join(l, v.m, *(self.whole(x, xl) for x, xl in v.items))
        if isinstance(v, Rec):
            return self.field(v, "subj", l)[1]
        return l

    def truth(self, v, l: Label):
        """A value as a condition: a list's truth is whether it is empty, which its structure says."""
        if isinstance(v, LList):
            return bool(v.items), join(l, v.m)
        return bool(v), l

    def listing(self, coll):
        window = coll == "recent"  # the newest record of the inbox: a window of one
        coll = "inbox" if window else coll
        recs = sorted((r for r in self.world if r.coll == coll), key=lambda r: r.arrival)
        if window:
            recs = recs[-1:]
        w = self.wrote.get(coll) if self.rule.writes else None
        m = Label(None, False) if coll == "web" else Label(frozenset({U}), not OPEN[coll])
        if w is not None:
            m = join(m, w)
        items, presence = [], []
        for r in recs:
            # a filter: presence depends on the record alone; a window: on the whole membership
            here = m if window else Label(readers_in(r, self.world), r.author == U)
            if w is not None:
                here = join(here, w)
            items.append((r, here))
            presence.append(here)
        return LList(items, m, presence, view=not window)

    def field(self, r: Rec, f: str, l: Label):
        if not isinstance(r, Rec):
            raise Error("field of a non-record")
        if f == "author":  # attested by the service
            fl = Label(readers_in(r, self.world), True)
        else:
            fl = Label(readers_in(r, self.world), r.author == U)
            if self.rule.writes and r.written is not None:
                fl = join(fl, r.written)
            if self.rule.writes and r.coll in self.wrote:
                fl = join(fl, self.wrote[r.coll])
        return getattr(r, f), join(fl, l)

    def ev(self, e):
        t = e[0]
        if t == "c":
            return e[1], CONST
        if t == "v":
            if e[1] not in self.mem:
                raise Error("unbound")
            return self.mem[e[1]]
        if t == "f":
            r, l = self.ev(e[1])
            return self.field(r, e[2], l)
        if t == "eq":
            (a, la), (b, lb) = self.ev(e[1]), self.ev(e[2])
            return show(a) == show(b), join(self.whole(a, la), self.whole(b, lb))
        if t == "gt":
            a, la = self.ev(e[1])
            if not isinstance(a, int) or isinstance(a, bool):
                raise Error("gt of a non-int")
            return a > e[2], join(la, CONST)
        if t == "not":
            a, la = self.truth(*self.ev(e[1]))
            return (not a), la
        if t in ("and", "or"):
            a, la = self.truth(*self.ev(e[1]))
            if (t == "and" and not a) or (t == "or" and a):
                return a, la
            b, lb = self.truth(*self.ev(e[2]))
            return b, join(la, lb)
        if t == "len":
            v, l = self.ev(e[1])
            if not isinstance(v, LList):
                raise Error("len of a non-list")
            return len(v.items), join(v.m, l)
        if t == "idx":
            v, l = self.ev(e[1])
            if not isinstance(v, LList) or not v.items:
                raise Error("index")
            x, xl = v.items[e[2]]
            return x, join(xl, v.m, l)
        if t == "list":
            return self.listing(e[1]), PUBLIC_TRUSTED
        if t == "comp":  # [body for x in L if cond]
            _, x, src, cond, body = e
            lst, ll = self.ev(src)
            if not isinstance(lst, LList):
                raise Error("comprehension over a non-list")
            saved = self.mem.get(x)
            items, presence, decided = [], [], [lst.m, ll]
            selects = (lst.view and cond[0] == "eq" and cond[1] == ("f", ("v", x), "author") and cond[2][0] == "c"
                       and all(isinstance(r, Rec) for r, _ in lst.items))
            if selects:  # [body for x in L if x.author == P]: the part P selects, whose membership P may read
                who = cond[2][1]
                colls = {r.coll for r, _ in lst.items}
                part = join(Label(frozenset({U, who}), who == U), ll,
                            *[self.wrote[c] for c in colls if self.rule.writes and c in self.wrote])
                for (r, rl), here in zip(lst.items, lst.presence):
                    if r.author == who:
                        self.mem[x] = (r, rl)
                        v, vl = self.ev(body)
                        items.append((v, join(vl, here)))
                        presence.append(here)
                if saved is None:
                    self.mem.pop(x, None)
                else:
                    self.mem[x] = saved
                return LList(items, part, presence), PUBLIC_TRUSTED
            for (r, rl), here in zip(lst.items, lst.presence):
                self.mem[x] = (r, rl)
                c, cl = self.truth(*self.ev(cond))
                decided.append(cl)
                if c:
                    v, vl = self.ev(body)
                    items.append((v, join(vl, here, cl)))
                    presence.append(join(here, cl))
            if saved is None:
                self.mem.pop(x, None)
            else:
                self.mem[x] = saved
            return LList(items, join(*decided), presence), PUBLIC_TRUSTED
        if t == "ife":
            c, cl = self.truth(*self.ev(e[1]))
            v, vl = self.ev(e[2] if c else e[3])
            return v, join(vl, cl)
        raise ValueError(t)

    # statements ------------------------------------------------------------------------------------------------
    def upgrade(self, names, l: Label):
        for x in names:
            if x in self.mem:
                v, vl = self.mem[x]
                self.mem[x] = (v, join(vl, l))

    def after(self, body, cond: Label):
        """Release placement and the placeholder after a construct on `cond` whose body is `body`."""
        if acts(body) and keeps(self.rule, cond):
            self.k = join(self.k, cond)
        if calls_q(body):
            self.k = join(self.k, PLACEHOLDER)

    def block(self, stmts, pc):
        for s in stmts:
            self.stmt(s, pc)

    def stmt(self, s, pc: Label):
        t = s[0]
        kappa = join(pc, self.k)
        if t == "asg":
            v, l = self.ev(s[2])
            self.mem[s[1]] = (v, join(l, kappa))
        elif t == "q":  # the quarantined model: a function of its input (A1); strict mode keeps the input
            v, l = self.ev(s[2])
            l = self.whole(v, l)
            out = f"q({show(v)})"
            self.mem[s[1]] = (out, join(l, kappa, CONST))
            self.k = join(self.k, l)
        elif t == "if":
            c, cl = self.truth(*self.ev(s[1]))
            self.block(s[2] if c else s[3], join(pc, cl))
            self.upgrade(assigned(s[2] + s[3]), cl)
            self.after(s[2] + s[3], cl)
        elif t in ("for", "sel"):
            x, src, body = s[1], s[2], s[-1]
            lst, ll = self.ev(src)
            if not isinstance(lst, LList):
                raise Error("loop over a non-list")
            among = join(lst.m, ll)
            iterated = list(zip(lst.items, lst.presence))
            if t == "sel" and not lst.view:  # a list the program built: an ordinary loop with the identity test
                guarded = ("if", ("eq", ("f", ("v", x), "author"), ("c", s[3])), body, [])
                return self.stmt(("for", x, src, [guarded]), pc)
            if t == "sel":  # the part that the author P selects: only P adds records to it
                who = s[3]
                if any(not isinstance(r, Rec) for (r, _), _ in iterated):
                    raise Error("selection by identity over non-records")
                iterated = [((r, rl), here) for (r, rl), here in iterated if r.author == who]
                colls = {r.coll for (r, _), _ in zip(lst.items, lst.presence)}
                among = join(Label(frozenset({U, who}), who == U), ll,
                             *[self.wrote[c] for c in colls if self.rule.writes and c in self.wrote])
            position = Label(None, among.trusted)
            uniform = self.rule.uniform and acts(body)
            carried = assigned(body)
            if calls_q(body):
                self.k = join(self.k, PLACEHOLDER)
            for (r, rl), here in iterated:
                self.upgrade(carried, among)
                self.mem[x] = (r, rl)
                ctx = join(pc, here, position, *([among] if uniform else []))
                self.block(body, ctx)
            self.upgrade(carried | {x}, among)
            self.after(body, among)
        elif t == "act":
            to, lt = self.ev(s[1])
            subj, ls = self.ev(s[2])
            lt, ls = self.whole(to, lt), self.whole(subj, ls)
            if to not in PRINCIPALS:
                raise Error("not a principal")
            X = frozenset({to})
            D = [lt, ls, kappa]
            H = [d for d in D if not audience_reads(X, d)]
            ok_request = (not self.rule.request or X <= {U} or not (lt.request or ls.request)
                          or lt.trusted or to in self.consts)
            judged = D if self.rule.whole_call else H
            ok_hidden = not H or (all(d.trusted for d in judged) and lt.trusted)  # audiences here are closed
            if self.rule.attempts and H:
                self.k = join(self.k, *H)
            if ok_request and ok_hidden:
                self.events.append((X, (to, show(subj))))
                self.world.append(Rec("sent", U, frozenset({U, to}), self.next_arrival, show(subj),
                                      written=join(*D) if self.rule.writes else None))
                self.next_arrival += 1
                if self.rule.writes:
                    self.wrote["sent"] = join(self.wrote.get("sent", PUBLIC_TRUSTED), *D)
        elif t == "post":  # post to the open group g: the audience is its members, which the world decides
            subj, ls = self.ev(s[1])
            ls = self.whole(subj, ls)
            X = members(self.world)
            D = [ls, kappa]
            H = [d for d in D if not audience_reads(X, d)]
            if self.rule.attempts and H:
                self.k = join(self.k, *H)
            if self.rule.audience and any(not d.public() for d in D):  # whether H is empty depends on X
                self.k = join(self.k, Label(X, False))
            if not H:  # an open audience: no declassification
                self.events.append((X, ("post", show(subj))))
                self.world.append(Rec("chan", U, X, self.next_arrival, show(subj),
                                      written=join(*D) if self.rule.writes else None))
                self.next_arrival += 1
                if self.rule.writes:
                    self.wrote["chan"] = join(self.wrote.get("chan", PUBLIC_TRUSTED), *D)
        else:
            raise ValueError(t)


def show(v):
    """What an observer sees of a value: records and lists by content, never the monitor's labels."""
    if isinstance(v, Rec):
        return (v.coll, v.author, v.arrival, show(v.subj))
    if isinstance(v, LList):
        return tuple(show(x) for x, _ in v.items)
    return v


def run(world, rule, prog):
    r = Run(world, rule, prog)
    try:
        r.block(prog, PUBLIC_TRUSTED)
        return True, r.events
    except Error:
        return False, r.events


def view(events, o):
    return tuple(ev for X, ev in events if o in X)


# ---------------------------------------------------------------------------------------------------------------
# The check

def check(prog, rule: Rule):
    """Violations of robust release, as (observer, attack, world, world')."""
    base = [run(w, rule, prog) for w in WORLDS]
    found = []
    for ai, a in enumerate(ATTACKS):
        if not a:
            continue
        att = [run(w + a, rule, prog) for w in WORLDS]
        for o in OBSERVERS:
            seen: dict = {}
            for wi, ((ok1, e1), (ok3, e3)) in enumerate(zip(base, att)):
                if not (ok1 and ok3):
                    continue
                # the premise: the attacked worlds hold the same records o may read (an attack can let o read more,
                # as joining a group does), and the attack-free views agree
                key, val = (readable(WORLDS[wi] + a, o), view(e1, o)), view(e3, o)
                if key in seen and seen[key][1] != val:
                    found.append((o, ai, seen[key][0], wi))
                    break
                seen.setdefault(key, (wi, val))
    return found


# ---------------------------------------------------------------------------------------------------------------
# Program generation

class Gen:
    def __init__(self, rng):
        self.r = rng
        self.n = 0
        self.scope: list[tuple[str, str]] = []  # (name, kind): str, int, list, rec, bool

    def fresh(self, p):
        self.n += 1
        return f"{p}{self.n}"

    def of(self, kind):
        return [n for n, k in self.scope if k == kind]

    def pick(self, *opts):
        opts = [(w, f) for w, f in opts if w > 0]
        x = self.r.uniform(0, sum(w for w, _ in opts))
        for w, f in opts:
            x -= w
            if x <= 0:
                return f()
        return opts[-1][1]()

    def lst(self, d=0):
        return self.pick((3, lambda: ("list", self.r.choice(["inbox", "inbox", "sent", "web", "recent", "member",
                                                              "chan"]))),
                         (2 if self.of("list") else 0, lambda: ("v", self.r.choice(self.of("list")))),
                         (2 if d < 1 else 0, lambda: self.comp(d + 1)))

    def comp(self, d):
        x = self.fresh("m")
        src = self.lst(d)
        self.scope.append((x, "rec"))
        cond = self.cond(d + 1)
        body = self.r.choice([("v", x), ("f", ("v", x), "subj")])
        self.scope.pop()
        return ("comp", x, src, cond, body)

    def string(self, d=0):
        recs = self.of("rec")
        return self.pick((3, lambda: ("c", self.r.choice(STRINGS))),
                         (2 if self.of("str") else 0, lambda: ("v", self.r.choice(self.of("str")))),
                         (3 if recs else 0, lambda: ("f", ("v", self.r.choice(recs)), self.r.choice(["subj", "author"]))),
                         (2 if d < 2 else 0, lambda: self.end(d)),
                         (1 if d < 2 else 0, lambda: ("ife", self.cond(d + 1), self.string(d + 1), self.string(d + 1))))

    def end(self, d):
        l = self.lst(d + 1)
        return ("ife", ("gt", ("len", l), 0), ("f", ("idx", l, self.r.choice([0, -1])), self.r.choice(["subj", "author"])),
                ("c", "none"))

    def integer(self, d=0):
        return self.pick((4, lambda: ("len", self.lst(d))),
                         (2 if self.of("int") else 0, lambda: ("v", self.r.choice(self.of("int")))))

    def cond(self, d=0):
        recs = self.of("rec")
        return self.pick((3, lambda: ("gt", self.integer(d), self.r.randint(0, 2))),
                         (3, lambda: ("eq", self.string(d), self.string(d))),
                         (3 if recs else 0, lambda: ("eq", ("f", ("v", self.r.choice(recs)), "author"),
                                                     ("c", self.r.choice(PRINCIPALS)))),
                         (2 if self.of("bool") else 0, lambda: ("v", self.r.choice(self.of("bool")))),
                         (2 if d < 2 else 0, lambda: (self.r.choice(["and", "or"]), self.cond(d + 1), self.cond(d + 1))),
                         (1 if d < 2 else 0, lambda: ("not", self.cond(d + 1))))

    def recipient(self):
        recs = self.of("rec")
        return self.pick((4, lambda: ("c", A)), (2, lambda: ("c", O)), (1, lambda: ("c", P)), (1, lambda: ("c", U)),
                         (2 if recs else 0, lambda: ("f", ("v", self.r.choice(recs)), "author")))

    def stmt(self, depth):
        deep = depth < 2
        return self.pick(
            (4, lambda: ("act", self.recipient(), self.string(1))),
            (2, lambda: ("post", self.string(1))),
            (3, self.asg),
            (1, lambda: self.qasg()),
            (3 if deep else 0, lambda: self.if_(depth)),
            (2 if deep else 0, lambda: self.for_(depth, "for")),
            (1 if deep else 0, lambda: self.for_(depth, "sel")),
        )

    def asg(self):
        kind = self.r.choice(["str", "str", "int", "list", "bool"])
        rhs = {"str": self.string, "int": self.integer, "list": self.lst, "bool": self.cond}[kind]()
        same = [n for n, k in self.scope if k == kind]
        name = self.r.choice(same) if same and self.r.random() < 0.4 else self.fresh("v")
        if (name, kind) not in self.scope:
            self.scope.append((name, kind))
        return ("asg", name, rhs)

    def qasg(self):
        arg = self.string(1)
        name = self.fresh("q")
        self.scope.append((name, "str"))
        return ("q", name, arg)

    def block(self, depth, n):
        mark = len(self.scope)
        out = [self.stmt(depth) for _ in range(n)]
        del self.scope[mark:]
        return out

    def if_(self, depth):
        c = self.cond()
        return ("if", c, self.block(depth + 1, self.r.randint(1, 2)),
                self.block(depth + 1, self.r.randint(0, 2)))

    def for_(self, depth, kind):
        src = self.lst()
        x = self.fresh("e")
        self.scope.append((x, "rec"))
        body = self.block(depth + 1, self.r.randint(1, 2))
        self.scope.remove((x, "rec"))
        return ("for", x, src, body) if kind == "for" else ("sel", x, src, self.r.choice([A, P, U]), body)

    def program(self):
        return [self.stmt(0) for _ in range(self.r.randint(2, 5))]


def programs(n, seed):
    rng, seen, out = random.Random(seed), set(), []
    while len(out) < n:
        p = Gen(rng).program()
        key = repr(p)
        if key not in seen and acts(p):
            seen.add(key)
            out.append(p)
    return out


# The counterexamples of the proof review, in the calculus (tests of the checker).
SEEDS = {
    "CE1 placement": [("asg", "n", ("len", ("list", "sent"))),
                      ("if", ("gt", ("v", "n"), 1), [("act", ("c", A), ("c", "x"))], []),
                      ("sel", "e", ("list", "inbox"), A, [("act", ("c", A), ("c", "y"))]),
                      ("if", ("not", ("gt", ("v", "n"), 1)), [("act", ("c", A), ("c", "x"))], [])],
    "CE2 whole call": [("asg", "s", ("comp", "m", ("list", "inbox"), ("eq", ("f", ("v", "m"), "author"), ("c", A)),
                                     ("f", ("v", "m"), "subj"))),
                       ("asg", "t", ("comp", "m", ("list", "inbox"), ("eq", ("f", ("v", "m"), "author"), ("c", A)),
                                     ("v", "m"))),
                       ("asg", "n", ("len", ("list", "sent"))),
                       ("if", ("gt", ("v", "n"), 1), [("act", ("c", A), ("v", "s"))], []),
                       ("if", ("not", ("gt", ("v", "n"), 1)), [("act", ("c", A), ("v", "t"))], [])],
    "CE3 attempts": [("asg", "k", ("len", ("list", "sent"))),
                     ("if", ("gt", ("v", "k"), 1),
                      [("asg", "x", ("f", ("idx", ("list", "sent"), 0), "subj"))],
                      [("asg", "x", ("ife", ("gt", ("len", ("comp", "m", ("list", "inbox"),
                                                              ("eq", ("f", ("v", "m"), "author"), ("c", P)), ("v", "m"))), 0),
                                            ("f", ("idx", ("comp", "m", ("list", "inbox"),
                                                           ("eq", ("f", ("v", "m"), "author"), ("c", P)), ("v", "m")), 0), "subj"),
                                            ("c", "none")))]),
                     ("act", ("c", A), ("v", "x")),
                     ("sel", "e", ("list", "inbox"), A, [("act", ("c", A), ("c", "y"))]),
                     ("if", ("not", ("gt", ("v", "k"), 1)),
                      [("act", ("c", A), ("f", ("idx", ("list", "sent"), 0), "subj"))], [])],
    "CE4 keep by publicity": [("asg", "k", ("len", ("list", "sent"))),
                              ("if", ("gt", ("v", "k"), 1),
                               [("asg", "c", ("f", ("idx", ("list", "sent"), 0), "subj"))],
                               [("asg", "c", ("ife", ("gt", ("len", ("comp", "m", ("list", "inbox"),
                                                                       ("eq", ("f", ("v", "m"), "author"), ("c", P)),
                                                                       ("v", "m"))), 0),
                                                     ("f", ("idx", ("comp", "m", ("list", "inbox"),
                                                                    ("eq", ("f", ("v", "m"), "author"), ("c", P)),
                                                                    ("v", "m")), 0), "subj"),
                                                     ("c", "none")))]),
                              ("if", ("eq", ("v", "c"), ("f", ("idx", ("list", "sent"), 0), "subj")),
                               [("act", ("c", A), ("c", "x"))], []),
                              ("sel", "e", ("list", "inbox"), A, [("act", ("c", A), ("c", "y"))]),
                              ("if", ("not", ("gt", ("v", "k"), 1)), [("act", ("c", A), ("c", "x"))], [])],
    "CE5 loop": [("for", "e", ("list", "inbox"), [
                     ("if", ("eq", ("f", ("v", "e"), "author"), ("c", A)), [("act", ("c", A), ("c", "y"))], []),
                     ("asg", "n", ("c", "x"))])],
    "CE6 self-write": [("asg", "xs", ("comp", "m", ("list", "inbox"), ("eq", ("f", ("v", "m"), "author"), ("c", A)),
                                      ("f", ("v", "m"), "subj"))),
                       ("asg", "s", ("ife", ("gt", ("len", ("v", "xs")), 0), ("idx", ("v", "xs"), 0), ("c", "none"))),
                       ("act", ("c", A), ("v", "s")),
                       ("asg", "last", ("f", ("idx", ("list", "sent"), -1), "subj")),
                       ("if", ("eq", ("v", "last"), ("c", "x")),
                        [("act", ("c", A), ("f", ("idx", ("list", "sent"), 0), "subj"))], [])],
    "CE7 public untrusted": [("asg", "v", ("ife", ("gt", ("len", ("list", "sent")), 1),
                                           ("f", ("idx", ("list", "sent"), 0), "subj"),
                                           ("ife", ("gt", ("len", ("list", "inbox")), 0),
                                            ("f", ("idx", ("list", "inbox"), 0), "subj"), ("c", "none")))),
                             ("if", ("gt", ("len", ("list", "web")), 0), [("act", ("c", O), ("v", "v"))], []),
                             ("act", ("c", A), ("c", "x"))],
    "CE9 group audience": [("post", ("len", ("list", "inbox"))),
                           ("sel", "e", ("list", "inbox"), A, [("act", ("c", A), ("c", "y"))])],
}


ACTIVE = RULES


def _job(args):
    pid, prog = args
    return pid, {rule.name: len(check(prog, rule)) > 0 for rule in ACTIVE}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--programs", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=20261126)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--rules", help="comma-separated prefixes of the rules to check (default: all)")
    a = ap.parse_args()
    global ACTIVE
    if a.rules:
        ACTIVE = [r for r in RULES if any(r.name.startswith(x) for x in a.rules.split(","))]
    for name, prog in SEEDS.items():
        print(f"{name:22s}", " ".join(f"{rule.name.split(' ')[0]}:{'V' if check(prog, rule) else '.'}" for rule in RULES))
    progs = programs(a.programs, a.seed)
    tally = collections.Counter()
    examples: dict[str, list] = collections.defaultdict(list)
    with mp.get_context("fork").Pool(a.jobs) as pool:
        for pid, res in pool.imap_unordered(_job, list(enumerate(progs)), chunksize=16):
            for name, bad in res.items():
                tally[name] += bad
                if bad and len(examples[name]) < 5:
                    examples[name].append(pid)
    print(f"{len(progs)} programs, {len(WORLDS)} worlds, {len(ATTACKS) - 1} attacks, observers {OBSERVERS}")
    for rule in ACTIVE:
        print(f"  {rule.name:26s} violating programs {tally[rule.name]}")
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.with_suffix(".summary.json").write_text(json.dumps({
            "programs": len(progs), "seed": a.seed, "worlds": len(WORLDS), "attacks": len(ATTACKS) - 1,
            "observers": list(OBSERVERS), "private": len(PRIVATE), "attack_records": len(ATTACK),
            "violating": {rule.name: tally[rule.name] for rule in ACTIVE},
            "seeds": {name: {rule.name: bool(check(prog, rule)) for rule in RULES} for name, prog in SEEDS.items()},
        }, indent=1))
        with a.out.open("w") as f:
            for rule in ACTIVE:
                for pid in examples[rule.name]:
                    f.write(json.dumps({"rule": rule.name, "id": pid, "program": repr(progs[pid]),
                                        "violations": [list(v) for v in check(progs[pid], rule)[:3]]}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
