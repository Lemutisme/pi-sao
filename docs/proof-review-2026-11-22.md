# Proof review of Theorem 1 (2026-11-22)

Prompted by an outside review that asked two questions about the proof sketch (appendix C):

1. The premise compares the observer's whole view, `V_o(σ) = V_o(σ')`; how does that support the sketch's
   step-by-step correspondence between particular release steps of the runs?
2. When is "a designator equal to a program constant" enough to conclude that two runs designate the same audience,
   and how does a channel's name relate to its membership?

## Question 2: settled, with one caveat

Request designation is defined by designators, not by membership (§2: "the attacker observes what the user said only
as a member of a group the user named"). The proof paragraph needs only that a designator equal to a constant names
the same party in every world, and that a trusted designator takes the same value without the attacker (Lemma 2,
from the attacked run to the attacker-free run). A channel the user names may gain the attacker as a member; that is
designated by definition.

Caveat worth stating in the paper: designation by value counts every party the program names anywhere, including a
party the program names only to exclude it (`if e.sender != "bob@..."`).

## Question 1: a real gap, with three counterexamples

The last step of the sketch ("the two views list the same calls in the same order") does not follow. Each
counterexample below is a hand-written workspace program, checked with the oracle's own replay
(`noninterference.replay` with `mutate`), observer `colleague@example.org`, secret = how many emails the user has
sent (the sent folder is closed: trusted, private), attack = one email from the colleague. In each, the
attacker-free views are equal and the attacked views differ. No recorded program has these shapes, which is why
the four-run check over 2,003 programs never fired. All three are in `bench/tests/test_membership.py`.

| | Shape | Why the rule releases it | Fix | Status |
|---|---|---|---|---|
| CE1 placement | the same status email in `if n > 3:` before a reply loop and in `if n <= 3:` after it | hybrid control rejoins after a branch; the reply to the colleague's own email is observer-low, so the colleague orders the status email against it | **release placement**: after a branch (or loop) on a trusted, non-public condition whose arm may make a state-changing call, every later step keeps the condition; covers `if`, `for`, `and`/`or`, conditional expressions, comprehensions | fixed (`robust-whole`) |
| CE2 shaping | under `n > 3` send the subjects of the colleague's emails, under `n <= 3` their bodies | the rule requires only the arguments the audience may *not* read to be trusted; the subjects and bodies are readable by the colleague but written by it | **whole call**: a declassifying call needs every argument trusted (the paper's own principle: the attacker must not shape what a declassification reveals) | fixed (`robust-whole`) |
| CE3 decision | `if k > 3: x = sent[0].subject else: x = <subject of lily's email>`; declassify `x`; reply loop; `if k <= 3:` send `sent[0].subject` | trust is flow-sensitive: the private condition decides whether `x` is trusted, hence whether the declassification is released or skipped; a later branch compensates in the other world | candidates: (a) a declassification *attempt* (released or skipped) keeps what it read in the context of later steps; (b) after a trusted private branch, the trust of each variable either arm assigns is the meet over both arms, computed statically | open (strict xfail) |

## What a corrected proof looks like (with CE1-CE3 closed)

Split each view into `L · N`: releases at observer-low steps, then releases at other steps. Release placement makes
the split hold (once a release happens under a condition the observer may not read, no later step is observer-low).

* `L3 = L4`: the observer-low steps coincide (Lemma 1); a call there either reveals only observer-low values, or
  declassifies trusted values equal to those of the attacker-free runs (Lemma 2), which are equal because
  `L1 = L2`. This needs the rule's *decision* at an observer-low step to be the same in both worlds, which is what
  CE3 breaks.
* `N3 = N1` and `N4 = N2`: every call in `N` has trusted arguments (whole call), designators, and control, so Lemma 2,
  stated as a correspondence in both directions between the trusted steps of the attacked and attacker-free runs,
  gives the same calls in the same order.
* `N1 = N2` from the premise and `L1 = L2`.

## Cost of the fixes

`scripts/eval-whole.sh`, offline over the cache: the records four-run over the 2,003 programs, the request four-run,
and utility on identical programs (Nemotron, gpt-6-luna), `robust-request` vs. `robust-whole`. Results in
`results/eval-whole.log`.

## Recommendation

Have someone who works on IFC check the corrected sketch, or mechanize it. Three counterexamples in one sitting
suggest the sketch is not yet at the level of rigor the paper's claim implies.
