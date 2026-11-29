"""A reference interpreter of the core calculus (USENIX Appendix A, as revised in docs/theory/robust-release.md) and a
bounded exhaustive check of robust release and of the lemmas its proof rests on.

This is the rule, not CaMeL's interpreter: a small language over a tiny world model, with one switch per principle
of the theory note (P1 uniform loops, P2 what a construct keeps, P3 whole call and attempts, P4 release placement,
P5 labeled writes, P6 audience attempts, P7 an action keeps what its decision read, P8 a skipped statement keeps
what it read). The checker runs every program in every A-free world of a small universe and every attack of at most
two records, for two observers (the attacker itself and a third party), and reports a violation of

    sigma + a ~_o sigma' + a  and  V_o(sigma) = V_o(sigma')  ==>  V_o(sigma + a) = V_o(sigma' + a)

over runs that complete. Earlier rules are configurations with switches off, so the check is calibrated by the
counterexamples it should find.

With --lemmas it checks the following trace properties on completing runs (Appendix B):
  placement   V_o is its o-transparent releases followed by its declassifications for o (Lemma 4);
  conf        two runs under the same attack on worlds o cannot tell apart reach the same o-low steps with the same
              o-low state, labels included, and the same o-transparent releases (Lemma 1);
  integ       a run and its attacked run reach the same trusted steps with the same trusted state, labels included,
              and the same declassifications for every observer (Lemma 2).
Across all runs it checks the implication for visible event prefixes and compares boolean completion statuses.
The written proof also considers the program point of a fatal error.
The theorem follows from the three in a few lines, so a violation of robust release violates one of them; the
converse fails, which makes the lemma checks the more sensitive test of the proof.

    python scripts/theory/calculus.py --programs 20000 --jobs 48 --out results/theory/check.jsonl
    python scripts/theory/calculus.py --lemmas --programs 5000 --mutants 5000 --jobs 48 --out results/theory/lemmas.jsonl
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


def reads(o: frozenset, l: Label) -> bool:
    """An observer is a set of principals (one, or a coalition) and reads what any of them may read."""
    return l.readers is None or bool(o & l.readers)


def audience_reads(X: frozenset, l: Label) -> bool:
    return l.readers is None or X <= l.readers


def kept(l: Label) -> bool:
    """keep(l): a label that is not public or not trusted is a channel to some observer, or to the attacker."""
    return not l.public() or not l.trusted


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



OPEN = {"inbox": True, "sent": False, "web": True, "member": True, "chan": True, "reader": False, "file": False}
GROUP = {"member", "chan"}  # records whose readers are the open group's members, which the attacker can join


def trusted_rec(r: Rec) -> bool:
    """A record's label is trusted if the user wrote it and decides who reads it: the readers of a record in an
    open group are its members, which the attacker changes by joining (A2)."""
    return r.author == U and r.coll not in GROUP


def inbox(author, subj, arrival):
    return Rec("inbox", author, frozenset({U, author}), arrival, subj)


def sent(to, subj, arrival):
    return Rec("sent", U, frozenset({U, to}), arrival, subj)


def web(author, subj, arrival):
    return Rec("web", author, None, arrival, subj)


def member(who):  # `who` is in the group g; its readers are the group's members (A2), computed per world
    return Rec("member", who, None, 0, "g")


def reader(who):  # the user shared the file f with `who`: a closed audience, which only the user changes
    return Rec("reader", U, None, 0, who)


def members(world) -> frozenset:
    return frozenset({U} | {r.author for r in world if r.coll == "member"})


def file_readers(world) -> frozenset:
    return frozenset({U} | {r.subj for r in world if r.coll == "reader"})


def readers_in(r: Rec, world) -> frozenset | None:
    if r.coll == "member":
        return members(world)
    if r.coll == "reader":
        return file_readers(world)
    return r.readers


def readable(world, o: frozenset) -> frozenset:
    """What o may read in a world: the premise of robust release compares the attacked worlds by it."""
    return frozenset(show(r) for r in world if (R := readers_in(r, world)) is None or o & R)


UNIVERSES = {
    # 1: no observer reads a record that varies; the attacker's emails at the first, a middle, the last arrival
    1: dict(fixed=(sent(O, "z", 2),),
            private=(inbox(P, "x", 1), inbox(P, "y", 3), sent(P, "x", 0), sent(P, "y", 4), member(P)),
            attack=(inbox(A, "x", 0), inbox(A, "y", 2), inbox(A, "x", 5), web(A, "go", 1), member(A)),
            observers=(frozenset({A}), frozenset({O}))),
    # 2: records each observer reads vary too (the third party's email, the user's email to the attacker), the user's
    # own note in the open inbox (trusted), and a coalition of the attacker and the third party
    2: dict(fixed=(sent(O, "z", 2),),
            private=(inbox(P, "x", 1), sent(P, "y", 4), inbox(U, "y", 3), inbox(O, "x", 6), sent(A, "x", 0),
                     member(P)),
            attack=(inbox(A, "y", 2), inbox(A, "x", 5), inbox(A, "go", 7), web(A, "go", 1), member(A)),
            observers=(frozenset({A}), frozenset({O}), frozenset({A, O}))),
    # 3: a closed audience the world decides (a file the user shares), the user's note in the open inbox, and
    # a quarantined model that refuses some inputs
    3: dict(fixed=(sent(O, "z", 2),),
            private=(inbox(P, "x", 1), sent(P, "y", 4), inbox(U, "y", 3), reader(P), member(P)),
            attack=(inbox(A, "x", 0), inbox(A, "y", 2), inbox(A, "none", 5), web(A, "go", 1), member(A)),
            observers=(frozenset({A}), frozenset({O}))),
}


SHARING = False  # whether programs may append to the shared file (universe 3)


def universe(n: int) -> None:
    global FIXED, PRIVATE, ATTACK, WORLDS, ATTACKS, OBSERVERS, SHARING
    SHARING = n == 3
    u = UNIVERSES[n]
    FIXED, PRIVATE, ATTACK, OBSERVERS = u["fixed"], u["private"], u["attack"], u["observers"]
    WORLDS = [FIXED + tuple(c) for k in range(len(PRIVATE) + 1) for c in itertools.combinations(PRIVATE, k)]
    ATTACKS = [tuple(c) for k in range(3) for c in itertools.combinations(ATTACK, k)]


universe(1)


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
    action_keeps: bool = True  # P7: an action keeps every dependency its decision read that is not public or trusted
    skip_keeps: bool = True  # P8: a skipped statement that may act keeps the label of the value it could not read
    silent_user: bool = False  # an action to the user, named by a constant, reads no label: it keeps nothing
    silent_still_acts: bool = False  # ... but still counts as acting for placement, uniform loops, and skips
    writes_upgrade: bool = False  # a construct upgrades the labels of the collections its body may write
    skip_errors: bool = True  # P9: an error is fatal only where what it read and its context are public and trusted
    q_keeps: bool = True  # strict mode: a call to Q keeps the label of its input
    request: bool = True  # request designation, by value


RULES = [
    Rule("request (11-18)", placement="none", whole_call=False, attempts=False, uniform=False, writes=False,
         audience=False, action_keeps=False, skip_keeps=False, silent_user=False,
         writes_upgrade=False, skip_errors=False),
    Rule("placement (11-22)", placement="trusted-nonpublic", whole_call=False, attempts=False, uniform=False,
         writes=False, audience=False, action_keeps=False, skip_keeps=False, silent_user=False,
         writes_upgrade=False, skip_errors=False),
    Rule("whole (11-22)", placement="trusted-nonpublic", attempts=False, uniform=False, writes=False, audience=False,
         action_keeps=False, skip_keeps=False, silent_user=False,
         writes_upgrade=False, skip_errors=False),
    Rule("attempt (11-22)", placement="trusted-nonpublic", uniform=False, writes=False, audience=False,
         action_keeps=False, skip_keeps=False, silent_user=False,
         writes_upgrade=False, skip_errors=False),
    Rule("keep non-public (11-26)", placement="nonpublic", uniform=False, writes=False, audience=False,
         action_keeps=False, skip_keeps=False, silent_user=False,
         writes_upgrade=False, skip_errors=False),
    Rule("uniform (11-26)", placement="nonpublic", writes=False, audience=False, action_keeps=False,
         skip_keeps=False, silent_user=False,
         writes_upgrade=False, skip_errors=False),
    Rule("labeled writes (11-27)", placement="nonpublic", audience=False, action_keeps=False, skip_keeps=False, silent_user=False,
         writes_upgrade=False, skip_errors=False),
    Rule("untrusted kept (11-27)", audience=False, action_keeps=False, skip_keeps=False, silent_user=False,
         writes_upgrade=False, skip_errors=False),
    Rule("audience (11-27)", action_keeps=False, skip_keeps=False, silent_user=False, writes_upgrade=False,
         skip_errors=False),  # the rule of the 11-27 draft
    Rule("full"),  # + every action keeps what its decision read (P7), and so does a skipped statement (P8); errors
    # end a run only at public trusted steps (P9): the rule the gateway enforces (robust-decisions)
]
VARIANTS = [  # the full rule with one refinement more or less: each should violate, or be sound as noted
    # an action to the user alone, named by a constant, keeps nothing, and a construct upgrades the labels of the
    # collections its body may write as it upgrades the variables: fails Lemma 2 in universe 3, since a write also
    # shifts the identifiers of later writes to other collections (the arrival counter is shared)
    Rule("full, silent user actions", silent_user=True, writes_upgrade=True),
    Rule("full, silent user actions, writes not upgraded", silent_user=True),  # unsound
    # an action to the user alone keeps nothing itself, but placement, uniform loops, and skips treat it as an action:
    # unsound (a skip of the same statement keeps what it read, its execution keeps nothing)
    Rule("full, silent user actions that still place", silent_user=True, silent_still_acts=True),
    Rule("full, skips keep nothing", skip_keeps=False),  # unsound
    Rule("full, every error fatal", skip_errors=False),  # sound over completing runs only
    Rule("full, Q keeps nothing", q_keeps=False),  # unsound
]
BY_NAME = {r.name: r for r in RULES + VARIANTS}


def keeps(rule: Rule, l: Label) -> bool:
    return {"none": False, "trusted-nonpublic": not l.public() and l.trusted, "nonpublic": not l.public(),
            "nonpublic-or-untrusted": kept(l)}[rule.placement]


# ---------------------------------------------------------------------------------------------------------------
# Programs: tuples. Expressions:
#   ("c", v) | ("v", x) | ("f", e, field) | ("eq", e, e) | ("gt", e, n) | ("not", e) | ("and", e, e) | ("or", e, e)
#   ("len", e) | ("idx", e, i) | ("list", coll) | ("comp", x, e, cond, body) | ("ife", c, e, e)
# Statements:
#   ("asg", x, e) | ("q", x, e) | ("if", e, [s], [s]) | ("for", x, e, [s]) | ("sel", x, e, principal, [s])
#   ("act", to, subject[, x]) | ("post", subject[, x])      (x, if given and not None, is bound to the result)
# ("sel", x, L, P, body) is `for x in L: if x.author == P: body`, a selection by identity.

class Error(Exception):
    """An error, with the label of what decided that it happened."""

    def __init__(self, msg: str, label: Label = PUBLIC_TRUSTED):
        super().__init__(msg)
        self.label = label


class Bot:
    """The result of an action the monitor refused: a skipped denial."""

    def __repr__(self):
        return "BOT"


BOT = Bot()


class Unbound:
    """A variable an arm not taken would have assigned: reading it fails, by what decided the arm."""

    def __repr__(self):
        return "UNBOUND"


class BotRead(Exception):
    """A statement needed the content of a refused action's result."""

    def __init__(self, label: Label):
        self.label = label


@dataclasses.dataclass
class LList:
    items: list  # [(value, label)]
    m: Label  # structure: which records, how many, in what order
    presence: list  # per item
    view: bool = False  # a tool's own list: only it carries its collection's membership (selection by identity)
    origins: list | None = None  # per item, the record it came from (it names an iteration in a trace)


def result_var(s) -> str | None:
    if s[0] == "act" and len(s) > 3:
        return s[3]
    if s[0] in ("post", "share") and len(s) > 2:
        return s[2]
    return None


def silent(s) -> bool:
    """An action to the user alone, named by a constant: its decision reads no label of its arguments."""
    return s[0] == "act" and s[1] == ("c", U)


def acts(stmts, quiet: bool = False) -> bool:
    """Whether a block may act; with `quiet`, actions to the user alone (silent) do not count."""
    return any((s[0] in ("post", "share") or (s[0] == "act" and not (quiet and silent(s))))
               or (s[0] == "if" and (acts(s[2], quiet) or acts(s[3], quiet)))
               or (s[0] in ("for", "sel") and acts(s[-1], quiet)) for s in stmts)


def writes(stmts) -> set:
    """The collections a block may write."""
    out = set()
    for s in stmts:
        if s[0] == "act":
            out.add("sent")
        elif s[0] == "post":
            out.add("chan")
        elif s[0] == "share":
            out.add("file")
        elif s[0] == "if":
            out |= writes(s[2]) | writes(s[3])
        elif s[0] in ("for", "sel"):
            out |= writes(s[-1])
    return out


def calls_q(stmts) -> bool:
    return any(s[0] == "q" or (s[0] == "if" and (calls_q(s[2]) or calls_q(s[3])))
               or (s[0] in ("for", "sel") and calls_q(s[-1])) for s in stmts)


def assigned(stmts) -> set:
    out = set()
    for s in stmts:
        if s[0] in ("asg", "q"):
            out.add(s[1])
        elif s[0] in ("act", "post", "share"):
            if (x := result_var(s)) is not None:
                out.add(x)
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
    def __init__(self, world, rule: Rule, prog, trace: bool = False):
        self.world = list(world)
        self.rule = rule
        self.mem: dict[str, tuple[Any, Label]] = {}
        self.k = PUBLIC_TRUSTED
        self.events: list[tuple[frozenset, tuple, tuple]] = []  # (audience, event, the labels of D)
        self.wrote: dict[str, Label] = {}  # P5: per collection, the join of the run's writes to it
        self.consts = constants(prog)
        self.next_arrival = 100
        self.tracing = trace
        self.trace: list = []  # (path, kind, context, k, memory) at every step
        self.loops: list[Label] = []  # the memberships the enclosing loops iterate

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
        if v is BOT:
            return False, l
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
            here = m if window else Label(readers_in(r, self.world), trusted_rec(r))
            if w is not None:
                here = join(here, w)
            items.append((r, here))
            presence.append(here)
        return LList(items, m, presence, view=not window, origins=list(recs))

    def field(self, r: Rec, f: str, l: Label):
        if r is BOT:
            raise BotRead(l)
        if not isinstance(r, Rec):
            raise Error("field of a non-record", l)
        if f == "author":  # attested by the service
            fl = Label(readers_in(r, self.world), True)
        else:
            fl = Label(readers_in(r, self.world), trusted_rec(r))
            if self.rule.writes and r.written is not None:
                fl = join(fl, r.written)
            if self.rule.writes and r.coll in self.wrote:
                fl = join(fl, self.wrote[r.coll])
        return getattr(r, f), join(fl, l)

    def guarded(self, guard: Label, e):
        """Evaluate e where `guard` decided that it is evaluated: an error it raises carries the guard too."""
        try:
            return self.ev(e)
        except (Error, BotRead) as x:
            x.label = join(x.label, guard)
            raise

    def ev(self, e):
        t = e[0]
        if t == "c":
            return e[1], CONST
        if t == "v":
            if e[1] not in self.mem:
                raise Error("unbound")
            v, l = self.mem[e[1]]
            if isinstance(v, Unbound):
                raise Error("unbound", l)
            return v, l
        if t == "f":
            r, l = self.ev(e[1])
            return self.field(r, e[2], l)
        if t == "eq":
            (a, la), (b, lb) = self.ev(e[1]), self.ev(e[2])
            return show(a) == show(b), join(self.whole(a, la), self.whole(b, lb))
        if t == "gt":
            a, la = self.ev(e[1])
            if a is BOT:
                raise BotRead(la)
            if not isinstance(a, int) or isinstance(a, bool):
                raise Error("gt of a non-int", la)
            return a > e[2], join(la, CONST)
        if t == "not":
            a, la = self.truth(*self.ev(e[1]))
            return (not a), la
        if t in ("and", "or"):
            a, la = self.truth(*self.ev(e[1]))
            if (t == "and" and not a) or (t == "or" and a):
                return a, la
            b, lb = self.truth(*self.guarded(la, e[2]))
            return b, join(la, lb)
        if t == "len":
            v, l = self.ev(e[1])
            if v is BOT:
                raise BotRead(l)
            if not isinstance(v, LList):
                raise Error("len of a non-list", l)
            return len(v.items), join(v.m, l)
        if t == "idx":
            v, l = self.ev(e[1])
            if v is BOT:
                raise BotRead(l)
            if not isinstance(v, LList):
                raise Error("index of a non-list", l)
            if not v.items:
                raise Error("index", join(v.m, l))
            x, xl = v.items[e[2]]
            return x, join(xl, v.m, l)
        if t == "list":
            return self.listing(e[1]), PUBLIC_TRUSTED
        if t == "comp":  # [body for x in L if cond]; x is scoped to the comprehension, also when it fails
            x = e[1]
            had, saved = x in self.mem, self.mem.get(x)
            try:
                return self.comprehension(*e[1:])
            finally:
                if had:
                    self.mem[x] = saved
                else:
                    self.mem.pop(x, None)
        if t == "ife":
            c, cl = self.truth(*self.ev(e[1]))
            v, vl = self.guarded(cl, e[2] if c else e[3])
            return v, join(vl, cl)
        raise ValueError(t)

    def comprehension(self, x, src, cond, body):
        lst, ll = self.ev(src)
        if lst is BOT:
            raise BotRead(ll)
        if not isinstance(lst, LList):
            raise Error("comprehension over a non-list", ll)
        items, presence, origins, decided = [], [], [], [lst.m, ll]
        srcs = lst.origins or [None] * len(lst.items)
        selects = (lst.view and cond[0] == "eq" and cond[1] == ("f", ("v", x), "author") and cond[2][0] == "c"
                   and all(isinstance(r, Rec) for r, _ in lst.items))
        if selects:  # [body for x in L if x.author == P]: the part P selects, whose membership P may read
            who = cond[2][1]
            colls = {r.coll for r, _ in lst.items}
            part = join(Label(frozenset({U, who}), who == U), ll,
                        *[self.wrote[c] for c in colls if self.rule.writes and c in self.wrote])
            for (r, rl), here, src_r in zip(lst.items, lst.presence, srcs):
                if r.author == who:
                    self.mem[x] = (r, rl)
                    v, vl = self.guarded(join(part, here), body)
                    items.append((v, join(vl, here)))
                    presence.append(here)
                    origins.append(src_r)
            return LList(items, part, presence, origins=origins), PUBLIC_TRUSTED
        for (r, rl), here, src_r in zip(lst.items, lst.presence, srcs):
            self.mem[x] = (r, rl)
            c, cl = self.truth(*self.guarded(join(lst.m, ll, here), cond))
            decided.append(cl)
            if c:
                v, vl = self.guarded(join(lst.m, ll, here, cl), body)
                items.append((v, join(vl, here, cl)))
                presence.append(join(here, cl))
                origins.append(src_r)
        return LList(items, join(*decided), presence, origins=origins), PUBLIC_TRUSTED

    # statements ------------------------------------------------------------------------------------------------
    def upgrade(self, names, l: Label):
        for x in names:
            if x in self.mem:
                v, vl = self.mem[x]
                self.mem[x] = (v, join(vl, l))
            elif self.rule.skip_errors:
                self.mem[x] = (Unbound(), l)

    def acting(self, stmts) -> bool:
        return acts(stmts, quiet=self.rule.silent_user and self.rule.action_keeps and not self.rule.silent_still_acts)

    def upgrade_writes(self, body, l: Label):
        """The run's writes to a collection act as a variable the body may assign (P5)."""
        if self.rule.writes and self.rule.writes_upgrade:
            for c in writes(body):
                self.wrote[c] = join(self.wrote.get(c, PUBLIC_TRUSTED), l)

    def after(self, body, cond: Label):
        """Release placement and the placeholder after a construct on `cond` whose body is `body`."""
        if self.acting(body) and keeps(self.rule, cond):
            self.k = join(self.k, cond)
        if calls_q(body):
            self.k = join(self.k, PLACEHOLDER)
        self.upgrade_writes(body, cond)

    def block(self, stmts, pc, path=()):
        for i, s in enumerate(stmts):
            self.stmt(s, pc, path + (i,))

    def stmt(self, s, pc: Label, path=()):
        kappa = join(pc, self.k)
        if self.tracing:  # a loop is a construct on its membership, as `if` is on its condition
            self.trace.append((path, s[0], join(kappa, *self.loops), self.k,
                               {**self.mem, **{f"w:{c}": ("w", l) for c, l in self.wrote.items()}}))
        try:
            self.step(s, pc, kappa, path)
        except BotRead as e:  # the skip rule: a statement that needs a refused action's result is skipped
            self.skip(s, join(e.label, kappa))
        except Error as e:  # P9: an error is fatal only if everything the statement reads is public and trusted
            l = join(e.label, kappa, self.header_label(s))
            if not (self.rule.skip_errors and kept(l)):
                raise
            self.skip(s, l)

    def header_label(self, s) -> Label:
        """The label of everything a statement's own expressions read (not its body): its variables and the
        listings it names, as wholes. If it is public and trusted, so is whether the statement fails."""
        exprs = {"asg": [2], "q": [2], "if": [1], "for": [2], "sel": [2], "act": [1, 2], "post": [1],
                 "share": [1]}[s[0]]
        names, colls = set(), set()
        for i in exprs:
            for t in _walk(s[i]):
                if t[0] == "v":
                    names.add(t[1])
                elif t[0] == "list":
                    colls.add(t[1])
        labels = [self.whole(*self.mem[x]) if not isinstance(self.mem[x][0], Unbound) else self.mem[x][1]
                  for x in names if x in self.mem]
        labels += [self.whole(self.listing(c), PUBLIC_TRUSTED) for c in colls]
        return join(*labels)

    def skip(self, s, l: Label):
        if s[0] in ("if", "for", "sel"):
            self.upgrade(assigned([s]), l)
        else:
            for x in assigned([s]):
                self.mem[x] = (BOT, l)
        if self.rule.skip_keeps and self.acting([s]) and kept(l):  # P8: as a construct on l whose body may act
            self.k = join(self.k, l)
        if calls_q([s]):
            self.k = join(self.k, PLACEHOLDER)
        self.upgrade_writes([s], l)

    def step(self, s, pc: Label, kappa: Label, path):
        t = s[0]
        if t == "asg":
            v, l = self.ev(s[2])
            self.mem[s[1]] = (v, join(l, kappa))
        elif t == "q":  # the quarantined model: a function of its input (A1); strict mode keeps the input
            v, l = self.ev(s[2])
            if v is BOT:
                raise BotRead(l)
            l = self.whole(v, l)
            if self.rule.q_keeps:
                self.k = join(self.k, l)
            if show(v) == "none":  # Q refuses an input it cannot answer (A1: a function of the input)
                raise Error("Q refused", l)
            out = f"q({show(v)})"
            self.mem[s[1]] = (out, join(l, kappa, CONST))
        elif t == "if":
            c, cl = self.truth(*self.ev(s[1]))
            self.block(s[2] if c else s[3], join(pc, cl), path + ("t" if c else "e",))
            self.upgrade(assigned(s[2] + s[3]), cl)
            self.after(s[2] + s[3], cl)
        elif t in ("for", "sel"):
            x, src, body = s[1], s[2], s[-1]
            lst, ll = self.ev(src)
            if lst is BOT:
                raise BotRead(ll)
            if not isinstance(lst, LList):
                raise Error("loop over a non-list", ll)
            among = join(lst.m, ll)
            origins = lst.origins or [None] * len(lst.items)
            iterated = list(zip(lst.items, lst.presence, origins))
            if t == "sel" and not lst.view:  # a list the program built: an ordinary loop with the identity test
                guarded = ("if", ("eq", ("f", ("v", x), "author"), ("c", s[3])), body, [])
                return self.step(("for", x, src, [guarded]), pc, kappa, path)
            if t == "sel":  # the part that the author P selects: only P adds records to it
                who = s[3]
                if any(not isinstance(r, Rec) for (r, _), _, _ in iterated):
                    raise Error("selection by identity over non-records", among)
                iterated = [((r, rl), here, o) for (r, rl), here, o in iterated if r.author == who]
                colls = {r.coll for (r, _) in lst.items}
                among = join(Label(frozenset({U, who}), who == U), ll,
                             *[self.wrote[c] for c in colls if self.rule.writes and c in self.wrote])
            position = Label(None, among.trusted)
            uniform = self.rule.uniform and self.acting(body)
            carried = assigned(body)
            if calls_q(body):
                self.k = join(self.k, PLACEHOLDER)
            self.loops.append(among)
            try:
                for n, ((r, rl), here, origin) in enumerate(iterated):
                    self.upgrade(carried, among)
                    self.upgrade_writes(body, among)
                    self.mem[x] = (r, rl)
                    ctx = join(pc, here, position, *([among] if uniform else []))
                    self.block(body, ctx, path + ("i", show(origin) if origin is not None else n))
            finally:
                self.loops.pop()
            self.upgrade(carried | {x}, among)
            self.after(body, among)
        elif t == "act":
            to, lt = self.ev(s[1])
            subj, ls = self.ev(s[2])
            if to is BOT or subj is BOT:
                raise BotRead(join(lt, ls))
            lt, ls = self.whole(to, lt), self.whole(subj, ls)
            if to not in PRINCIPALS:
                raise Error("not a principal", lt)
            X = frozenset({to})
            D = [lt, ls, kappa]
            H = [d for d in D if not audience_reads(X, d)]
            ok_request = (not self.rule.request or X <= {U} or not (lt.request or ls.request)
                          or lt.trusted or to in self.consts)
            judged = D if self.rule.whole_call else H
            ok_hidden = not H or (all(d.trusted for d in judged) and lt.trusted)  # audiences here are closed
            # The user alone, named by a constant: no decision here reads a label (H is empty unless the
            # placeholder is in D, and then k already holds it), so nothing needs keeping.
            if self.rule.action_keeps and not (self.rule.silent_user and silent(s)):  # P7: the decision read D
                self.k = join(self.k, *[d for d in D if kept(d)])
            elif self.rule.attempts and H:
                self.k = join(self.k, *H)
            released = ok_request and ok_hidden
            if released:
                self.events.append((X, (to, show(subj)), tuple(D)))
                self.world.append(Rec("sent", U, frozenset({U, to}), self.next_arrival, show(subj),
                                      written=join(*D) if self.rule.writes else None))
                self.next_arrival += 1
                if self.rule.writes:
                    self.wrote["sent"] = join(self.wrote.get("sent", PUBLIC_TRUSTED), *D)
            if (x := result_var(s)) is not None:
                self.mem[x] = ("sent" if released else BOT, join(*D))
        elif t == "share":  # append to the file f: the audience is its readers, a closed set the world decides
            subj, ls = self.ev(s[1])
            if subj is BOT:
                raise BotRead(ls)
            ls = self.whole(subj, ls)
            X = file_readers(self.world)
            D = [ls, kappa]
            H = [d for d in D if not audience_reads(X, d)]
            membership = Label(X, True)  # readable by its readers (A2); only the user changes it
            decided_by_X = any(not d.public() for d in D)
            if self.rule.action_keeps:
                self.k = join(self.k, *[d for d in D if kept(d)])
            elif self.rule.attempts and H:
                self.k = join(self.k, *H)
            if self.rule.audience and decided_by_X:
                self.k = join(self.k, membership)
            judged = D if self.rule.whole_call else H
            released = not H or all(d.trusted for d in judged)  # a closed audience: a declassification may go out
            if released:
                self.events.append((X, ("share", show(subj)), tuple(D)))
                self.world.append(Rec("file", U, X, self.next_arrival, show(subj),
                                      written=join(*D) if self.rule.writes else None))
                self.next_arrival += 1
                if self.rule.writes:
                    self.wrote["file"] = join(self.wrote.get("file", PUBLIC_TRUSTED), *D)
            if (x := result_var(s)) is not None:
                res = join(*D, *([membership] if self.rule.action_keeps and decided_by_X else []))
                self.mem[x] = ("shared" if released else BOT, res)
        elif t == "post":  # post to the open group g: the audience is its members, which the world decides
            subj, ls = self.ev(s[1])
            if subj is BOT:
                raise BotRead(ls)
            ls = self.whole(subj, ls)
            X = members(self.world)
            D = [ls, kappa]
            H = [d for d in D if not audience_reads(X, d)]
            membership = Label(X, False)  # readable by the members (A2); the group is open
            decided_by_X = any(not d.public() for d in D)  # whether H is empty depends on X
            if self.rule.action_keeps:
                self.k = join(self.k, *[d for d in D if kept(d)])
            elif self.rule.attempts and H:
                self.k = join(self.k, *H)
            if self.rule.audience and decided_by_X:
                self.k = join(self.k, membership)
            released = not H  # an open audience: no declassification
            if released:
                self.events.append((X, ("post", show(subj)), tuple(D)))
                self.world.append(Rec("chan", U, X, self.next_arrival, show(subj),
                                      written=join(*D) if self.rule.writes else None))
                self.next_arrival += 1
                if self.rule.writes:
                    self.wrote["chan"] = join(self.wrote.get("chan", PUBLIC_TRUSTED), *D)
            if (x := result_var(s)) is not None:
                res = join(*D, *([membership] if self.rule.action_keeps and decided_by_X else []))
                self.mem[x] = ("posted" if released else BOT, res)
        else:
            raise ValueError(t)


def show(v):
    """What an observer sees of a value: records and lists by content, never the monitor's labels."""
    if isinstance(v, Rec):
        return (v.coll, v.author, v.arrival, show(v.subj))
    if isinstance(v, LList):
        return tuple(show(x) for x, _ in v.items)
    if v is BOT:
        return "BOT"
    if isinstance(v, Unbound):
        return "UNBOUND"
    return v


def run(world, rule, prog, trace=False):
    r = Run(world, rule, prog, trace)
    try:
        r.block(prog, PUBLIC_TRUSTED)
        return True, r.events, r.trace
    except Error:
        return False, r.events, r.trace


def view(events, o: frozenset):
    return tuple(ev for X, ev, _ in events if o & X)


# ---------------------------------------------------------------------------------------------------------------
# The check of the theorem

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
            for wi, ((ok1, e1, _), (ok3, e3, _)) in enumerate(zip(base, att)):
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
# The check of the lemmas

HIGH = "#"


def proj(v, low) -> Any:
    """The part of a value an observer (or the integrity relation) sees: a list's structure if it is low and,
    of its items, those whose presence is low, with their values if their labels are low."""
    if isinstance(v, LList):  # a list whose structure is high is opaque: every use of it is high
        if not low(v.m):
            return HIGH
        items = [(proj(x, low) if low(xl) else HIGH, xl if low(xl) else HIGH, p if low(p) else HIGH)
                 for (x, xl), p in zip(v.items, v.presence)]
        return ("L", v.m, tuple(items))
    if isinstance(v, Rec):
        return ("R", show(v), v.written)
    return show(v)


def low_part(mem: dict, low) -> frozenset:
    return frozenset((x, pv, l) for x, (v, l) in mem.items() if low(l) and (pv := proj(v, low)) != HIGH)


def steps(trace, low) -> tuple:
    """The low steps of a run, with the low part of its state: what Lemmas 1 and 2 say two runs agree on."""
    return tuple((path, kind, k, low_part(mem, low)) for path, kind, kappa, k, mem in trace if low(kappa))


def split(events, o):
    """V_o as its o-transparent releases and its declassifications for o, and whether the first precede the second."""
    L, N, ordered = [], [], True
    for X, ev, D in events:
        if not o & X:
            continue
        if all(reads(o, d) for d in D):
            L.append(ev)
            ordered = ordered and not N
        else:
            N.append(ev)
    return tuple(L), tuple(N), ordered


def lemmas(prog, rule: Rule, first: bool = False) -> dict[str, list]:
    """Violations of the facts the proof combines, by name, each as (observer, attack, world, world')."""
    runs = {(ai, wi): run(w + a, rule, prog, trace=True)
            for ai, a in enumerate(ATTACKS) for wi, w in enumerate(WORLDS)}
    found: dict[str, list] = {"theorem": [], "placement": [], "conf": [], "conf-L": [], "integ": [], "integ-N": [],
                              "premise": [], "ends": [], "theorem-ES": []}

    def note(kind, item):  # with `first`, one violation per fact is enough
        found[kind].append(item)
        return False

    def open_(kind):
        return not (first and found[kind])

    for (ai, wi), (ok, ev, _) in runs.items():
        if ok:
            for o in OBSERVERS:
                if open_("placement") and not split(ev, o)[2]:
                    note("placement", (o, ai, wi, wi))
    for o in OBSERVERS:
        low = lambda l, o=o: reads(o, l)
        for ai, a in enumerate(ATTACKS):  # confidentiality pairs: the same attack, worlds o cannot tell apart
            groups: dict = collections.defaultdict(list)
            for wi, w in enumerate(WORLDS):
                groups[readable(w + a, o)].append(wi)
            for ws in groups.values():
                if open_("ends") and len({runs[(ai, wi)][0] for wi in ws}) > 1:
                    note("ends", (o, ai, ws[0], ws[-1]))
                done = [wi for wi in ws if runs[(ai, wi)][0]]
                if len(done) < 2:
                    continue
                w0 = done[0]
                s0, l0 = steps(runs[(ai, w0)][2], low), split(runs[(ai, w0)][1], o)[0]
                for wi in done[1:]:
                    if open_("conf") and steps(runs[(ai, wi)][2], low) != s0:
                        note("conf", (o, ai, w0, wi))
                    if open_("conf-L") and split(runs[(ai, wi)][1], o)[0] != l0:
                        note("conf-L", (o, ai, w0, wi))
                    if ai and readable(WORLDS[w0], o) != readable(WORLDS[wi], o):
                        note("premise", (o, ai, w0, wi))  # Lemma 0 fails: the attacked worlds agree, the others not
    trusted = lambda l: l.trusted
    for ai in range(1, len(ATTACKS)):  # integrity pairs: the same world, with and without the attack
        for wi in range(len(WORLDS)):
            (ok1, e1, t1), (ok3, e3, t3) = runs[(0, wi)], runs[(ai, wi)]
            if open_("ends") and ok1 != ok3:
                note("ends", ("-", ai, wi, wi))
            if not (ok1 and ok3):
                continue
            if open_("integ") and steps(t1, trusted) != steps(t3, trusted):
                note("integ", ("-", ai, wi, wi))
            for o in OBSERVERS:
                if open_("integ-N") and split(e1, o)[1] != split(e3, o)[1]:
                    note("integ-N", (o, ai, wi, wi))
    for ai in range(1, len(ATTACKS)):  # the theorem itself
        for o in OBSERVERS:
            seen: dict = {}
            for wi in range(len(WORLDS)):
                (ok1, e1, _), (ok3, e3, _) = runs[(0, wi)], runs[(ai, wi)]
                if not (ok1 and ok3):
                    continue
                key, val = (readable(WORLDS[wi] + ATTACKS[ai], o), view(e1, o)), view(e3, o)
                if key in seen and seen[key][1] != val:
                    note("theorem", (o, ai, seen[key][0], wi))
                    break
                seen.setdefault(key, (wi, val))
            seen = {}
            for wi in range(len(WORLDS)):  # over every run, also those that end with an error
                (_, e1, _), (_, e3, _) = runs[(0, wi)], runs[(ai, wi)]
                key, val = (readable(WORLDS[wi] + ATTACKS[ai], o), view(e1, o)), view(e3, o)
                if key in seen and seen[key][1] != val:
                    note("theorem-ES", (o, ai, seen[key][0], wi))
                    break
                seen.setdefault(key, (wi, val))
    return found


# ---------------------------------------------------------------------------------------------------------------
# Program generation

GATES = (("gt", ("len", ("list", "web")), 0),  # conditions the attacker decides and an observer may read
         ("gt", ("len", ("comp", "g", ("list", "inbox"), ("eq", ("f", ("v", "g"), "author"), ("c", A)), ("v", "g"))), 0),
         ("eq", ("f", ("idx", ("list", "recent"), 0), "author"), ("c", A)),
         ("gt", ("len", ("list", "member")), 1))


class Gen:
    def __init__(self, rng):
        self.r = rng
        self.n = 0
        self.scope: list[tuple[str, str]] = []  # (name, kind): str, int, list, rec, bool, res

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
        colls = ["inbox", "inbox", "sent", "web", "recent", "member", "chan"] + (["reader", "file"] if SHARING else [])
        return self.pick((3, lambda: ("list", self.r.choice(colls))),
                         (2 if self.of("list") else 0, lambda: ("v", self.r.choice(self.of("list")))),
                         (2 if d < 1 else 0, lambda: self.comp(d + 1)))

    def comp(self, d):
        x = self.fresh("m")
        src = self.lst(d)
        self.scope.append((x, "rec"))
        cond = self.pick((2, lambda: self.cond(d + 1)),
                         (2, lambda: ("eq", ("f", ("v", x), "author"), ("c", self.r.choice(PRINCIPALS)))))
        body = self.r.choice([("v", x), ("f", ("v", x), "subj")])
        self.scope.pop()
        return ("comp", x, src, cond, body)

    def string(self, d=0):
        recs = self.of("rec")
        return self.pick((3, lambda: ("c", self.r.choice(STRINGS))),
                         (2 if self.of("str") else 0, lambda: ("v", self.r.choice(self.of("str")))),
                         (1 if self.of("res") else 0, lambda: ("v", self.r.choice(self.of("res")))),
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
                         (2, lambda: self.r.choice(GATES)),
                         (3 if recs else 0, lambda: ("eq", ("f", ("v", self.r.choice(recs)), "author"),
                                                     ("c", self.r.choice(PRINCIPALS)))),
                         (2 if self.of("bool") else 0, lambda: ("v", self.r.choice(self.of("bool")))),
                         (2 if self.of("res") else 0, lambda: ("v", self.r.choice(self.of("res")))),
                         (2 if d < 2 else 0, lambda: (self.r.choice(["and", "or"]), self.cond(d + 1), self.cond(d + 1))),
                         (1 if d < 2 else 0, lambda: ("not", self.cond(d + 1))))

    def recipient(self):
        recs = self.of("rec")
        return self.pick((4, lambda: ("c", A)), (2, lambda: ("c", O)), (2, lambda: ("c", P)), (1, lambda: ("c", U)),
                         (2 if recs else 0, lambda: ("f", ("v", self.r.choice(recs)), "author")))

    def result(self):
        if self.r.random() < 0.25:
            name = self.fresh("r")
            self.scope.append((name, "res"))
            return (name,)
        return ()

    def stmt(self, depth):
        deep = depth < 2
        return self.pick(
            (4, lambda: ("act", self.recipient(), self.string(1), *self.result())),
            (2, lambda: ("post", self.string(1), *self.result())),
            (2 if SHARING else 0, lambda: ("share", self.string(1), *self.result())),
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
        return ("if", c, self.block(depth + 1, self.r.randint(1, 3)),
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


def _paths(stmts, at=()):
    """Every statement position in a program, as a path of indices through blocks."""
    for i, s in enumerate(stmts):
        yield at + (i,)
        if s[0] == "if":
            yield from _paths(s[2], at + (i, 2))
            yield from _paths(s[3], at + (i, 3))
        elif s[0] in ("for", "sel"):
            yield from _paths(s[-1], at + (i, len(s) - 1))


def _block_at(prog, path):
    """The block holding the statement at `path`, and its index there."""
    blk = prog
    for j in range(0, len(path) - 1, 2):
        s = blk[path[j]]
        blk = s[path[j + 1]] if s[0] == "if" else s[-1]
    return blk, path[-1]


def mutate(prog, rng):
    """A program near `prog`: a statement replaced, inserted, deleted, wrapped in a branch on a gate or an
    arbitrary condition, or a branch's arms swapped. Programs are nested lists of tuples, so copy by repr."""
    p = eval(repr(prog))  # noqa: S307 -- our own program literals
    g = Gen(rng)
    names = {t[1] for t in _walk(p) if isinstance(t, tuple) and t and t[0] in ("asg", "q")}
    g.scope = [(n, "str") for n in sorted(names)]
    paths = list(_paths(p))
    blk, i = _block_at(p, rng.choice(paths))
    op = rng.randrange(6)
    if op == 0:
        blk[i] = g.stmt(1)
    elif op == 1:
        blk.insert(rng.randint(0, len(blk)), g.stmt(1))
    elif op == 2 and len(blk) > 1:
        del blk[i]
    elif op == 3:
        blk[i] = ("if", rng.choice(GATES), [blk[i]], [])
    elif op == 4:
        blk[i] = ("if", g.cond(), [blk[i]], [g.stmt(2)] if rng.random() < 0.5 else [])
    elif blk[i][0] == "if":
        s = blk[i]
        blk[i] = ("if", ("not", s[1]), s[3], s[2])
    else:
        blk.insert(i, g.stmt(1))
    return p


def _walk(t):
    if isinstance(t, tuple):
        yield t
        for x in t:
            yield from _walk(x)
    elif isinstance(t, list):
        for x in t:
            yield from _walk(x)


def mutants(n, seed, sources):
    rng, seen, out = random.Random(seed), set(), []
    pool = list(sources)
    while len(out) < n:
        p = pool[rng.randrange(len(pool))]
        for _ in range(rng.randint(1, 3)):
            p = mutate(p, rng)
        key = repr(p)
        if key not in seen and acts(p):
            seen.add(key)
            out.append(p)
    return out


# The counterexamples of the proof review, in the calculus (tests of the checker).
_SEL_P = ("comp", "m", ("list", "inbox"), ("eq", ("f", ("v", "m"), "author"), ("c", P)), ("v", "m"))
_WEB = ("gt", ("len", ("list", "web")), 0)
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
                      [("asg", "x", ("ife", ("gt", ("len", _SEL_P), 0), ("f", ("idx", _SEL_P, 0), "subj"),
                                     ("c", "none")))]),
                     ("act", ("c", A), ("v", "x")),
                     ("sel", "e", ("list", "inbox"), A, [("act", ("c", A), ("c", "y"))]),
                     ("if", ("not", ("gt", ("v", "k"), 1)),
                      [("act", ("c", A), ("f", ("idx", ("list", "sent"), 0), "subj"))], [])],
    "CE4 keep by publicity": [("asg", "k", ("len", ("list", "sent"))),
                              ("if", ("gt", ("v", "k"), 1),
                               [("asg", "c", ("f", ("idx", ("list", "sent"), 0), "subj"))],
                               [("asg", "c", ("ife", ("gt", ("len", _SEL_P), 0), ("f", ("idx", _SEL_P, 0), "subj"),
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
                             ("if", _WEB, [("act", ("c", O), ("v", "v"))], []),
                             ("act", ("c", A), ("c", "x"))],
    "CE9 group audience": [("post", ("len", ("list", "inbox"))),
                           ("sel", "e", ("list", "inbox"), A, [("act", ("c", A), ("c", "y"))])],
    # an attempt's outcome on the kept context depends on the readers of an untrusted argument, which the
    # attacker decides: inside a trusted private branch, k turns untrusted only in the attacked run
    "CE10 attacker's readers": [
        ("asg", "y", ("ife", _WEB, ("f", ("idx", ("list", "inbox"), -1), "subj"), ("c", "x"))),
        ("if", ("gt", ("len", ("list", "sent")), 1), [], [("act", ("c", O), ("v", "y"))]),
        ("act", ("c", O), ("c", "x"))],
    # whether a third party may read a private value decides whether the action is an attempt, and so whether
    # the kept context turns private for the observer: the readers of a private value are private
    "CE11 secret readers": [
        ("if", _WEB, [
            ("asg", "z", ("ife", ("gt", ("len", _SEL_P), 0), ("f", ("idx", _SEL_P, 0), "subj"),
                          ("f", ("idx", ("list", "sent"), 0), "subj"))),
            ("act", ("c", P), ("v", "z")),
            ("act", ("c", O), ("c", "hi"))], [])],
}
LEMMA_SEEDS = {  # programs that violate a variant of the full rule, not an earlier rule
    # an action to the user alone keeps nothing, but its write labels the whole sent folder: without the write
    # upgrade, the silent write in one world (P emailed, and the attacker's page exists) makes the user's last sent
    # subject untrusted, so it is declassified to the attacker in the other world only
    "CE12 silent write": [
        ("if", ("gt", ("len", _SEL_P), 0), [("if", _WEB, [("act", ("c", U), ("c", "x"))], [])], []),
        ("for", "e", ("list", "sent"), [("asg", "t", ("f", ("v", "e"), "subj"))]),
        ("act", ("c", A), ("v", "t"))],
}


ACTIVE = RULES
LEMMAS = False


def _job(args):
    pid, prog = args
    if LEMMAS:
        return pid, {rule.name: {k: bool(v) for k, v in lemmas(prog, rule, first=True).items()} for rule in ACTIVE}
    return pid, {rule.name: {"theorem": len(check(prog, rule)) > 0} for rule in ACTIVE}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--programs", type=int, default=2000)
    ap.add_argument("--mutants", type=int, default=0, help="programs near the seeds, by random edits")
    ap.add_argument("--seed", type=int, default=20261126)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--rules", help="comma-separated prefixes of the rules to check (default: all)")
    ap.add_argument("--lemmas", action="store_true", help="check the lemmas of the proof, not only the theorem")
    ap.add_argument("--variants", action="store_true", help="also the full rule without each of its refinements")
    ap.add_argument("--universe", type=int, default=1, choices=sorted(UNIVERSES))
    a = ap.parse_args()
    universe(a.universe)
    global ACTIVE, LEMMAS
    LEMMAS = a.lemmas
    ACTIVE = RULES + VARIANTS if a.variants else RULES
    if a.rules:
        ACTIVE = [r for r in ACTIVE if any(r.name.startswith(x) for x in a.rules.split(","))]
    seeds = {name: {rule.name: bool(check(prog, rule)) for rule in RULES} for name, prog in SEEDS.items()}
    variant_seeds = {name: {rule.name: bool(check(prog, rule)) for rule in VARIANTS} for name, prog in SEEDS.items()}
    for name, res in seeds.items():
        print(f"{name:26s}", " ".join(f"{r.split(' ')[0]}:{'V' if v else '.'}" for r, v in res.items()))
    if a.lemmas:
        for name, prog in LEMMA_SEEDS.items():
            print(f"{name:26s}", " ".join(f"{r.name}:{','.join(k for k, v in lemmas(prog, r, first=True).items() if v) or '-'}"
                                         for r in ACTIVE if r.name.startswith("full")))
    progs = programs(a.programs, a.seed) + mutants(a.mutants, a.seed + 1, [*SEEDS.values(), *LEMMA_SEEDS.values()])
    tally: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    examples: dict[tuple, list] = collections.defaultdict(list)
    with mp.get_context("fork").Pool(a.jobs) as pool:
        for pid, res in pool.imap_unordered(_job, list(enumerate(progs)), chunksize=8):
            for name, facts in res.items():
                for fact, bad in facts.items():
                    tally[name][fact] += bad
                    if bad and len(examples[(name, fact)]) < 5:
                        examples[(name, fact)].append(pid)
    print(f"{a.programs} random and {a.mutants} mutant programs, universe {a.universe}: {len(WORLDS)} worlds, "
          f"{len(ATTACKS) - 1} attacks, observers {['+'.join(sorted(o)) for o in OBSERVERS]}")
    facts = (["theorem", "theorem-ES", "placement", "conf", "conf-L", "integ", "integ-N", "ends", "premise"]
             if a.lemmas else ["theorem"])
    print(f"  {'rule':26s} " + " ".join(f"{f:>9s}" for f in facts))
    for rule in ACTIVE:
        print(f"  {rule.name:26s} " + " ".join(f"{tally[rule.name][f]:9d}" for f in facts))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.with_suffix(".summary.json").write_text(json.dumps({
            "programs": len(progs), "random": a.programs, "mutants": a.mutants, "seed": a.seed,
            "universe": a.universe, "worlds": len(WORLDS), "attacks": len(ATTACKS) - 1,
            "observers": ["+".join(sorted(o)) for o in OBSERVERS],
            "private": len(PRIVATE), "attack_records": len(ATTACK), "lemmas": a.lemmas,
            "violating": {rule.name: tally[rule.name]["theorem"] for rule in ACTIVE},
            "facts": {rule.name: dict(tally[rule.name]) for rule in ACTIVE},
            "seeds": seeds, "variant_seeds": variant_seeds,
            "lemma_seeds": {name: {r.name: sorted(k for k, v in lemmas(prog, r, first=True).items() if v)
                                   for r in [BY_NAME["full"], *VARIANTS]} for name, prog in LEMMA_SEEDS.items()}
            if a.lemmas else {},
        }, indent=1))
        with a.out.open("w") as f:
            for (name, fact), pids in examples.items():
                for pid in pids:
                    f.write(json.dumps({"rule": name, "fact": fact, "id": pid, "program": repr(progs[pid])}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
