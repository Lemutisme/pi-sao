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
| CE3 decision | `if k > 3: x = sent[0].subject else: x = <subject of lily's email>`; declassify `x`; reply loop; `if k <= 3:` send `sent[0].subject` | trust is flow-sensitive: the private condition decides whether `x` is trusted, hence whether the declassification is released or skipped; a later branch compensates in the other world | **attempt placement**: a declassification attempt (a call whose audience may not read some of its inputs), released or skipped, makes every later step depend on those inputs. (An alternative, not built: after a trusted private branch, give each variable either arm assigns the meet of the arms' trust, computed statically.) | fixed (`robust-attempt`) |

## A fourth counterexample (2026-11-26, found while writing the core calculus)

Release placement kept a condition only if it was trusted and not public. Trust is flow-sensitive and can differ
between the two worlds: in `_ASYMMETRIC` (`bench/tests/test_membership.py`), a branch on a value whose trust a
private condition decided is kept in the world where the value is trusted and dropped where it is not, so the
attacker's reply is released in one world only. Fix: keep every non-public condition (whether a condition the
observer may not read is public cannot differ between the worlds). The live gateway already did this (it does not
know the user's identities, so it kept every non-public condition); the replay policy `robust-attempt` now does
too. Cost: measured by `scripts/eval-attempt.sh` and `scripts/regen-attempt.sh` (results in `results/eval-sym.log`;
the comparison files of the earlier, asymmetric rule are in `results/ni/stale-attempt-asym/`).

## Superseded (2026-11-27)

The current theory, counterexamples 5-9, the full rule, the reference interpreter, and the mechanization
assessment are in `docs/theory/robust-release.md`; this file records the second and third passes.

## The core calculus

`paper-usenix/contents/parts/calculus.tex` (Appendix A of the USENIX build): syntax, labels
`<readers, trust, request>`, lists with structure and presence labels, listings under contracts, expression
evaluation, statement rules ASG, IF, FOR, ACT with the kept context `k` (release placement in IF/FOR, attempt
placement in ACT), the release condition `Rel` (whole call, request designation), skipped denials and errors, views.
The proof sketch (Appendix B) refers to its rules. Still a sketch: the lemmas are argued, not derived rule by rule.

## The corrected proof (appendix C, rewritten)

Split each view into `L · N`: releases at observer-low steps, then releases at other steps. Release placement makes
the split hold (once a release happens under a condition the observer may not read, no later step is observer-low).

* `L` holds the releases with nothing hidden (`H = ∅`); attempt placement and release placement put every
  release with `H ≠ ∅` after all of them (Lemma 4). `L3 = L4` and `L1 = L2` by Lemma 1, with the boundary at the
  same step in both runs of a pair.
* `N3 = N1` and `N4 = N2`: every call in `N` has trusted arguments (whole call), designators, and control, so Lemma 2,
  stated as a correspondence in both directions between the trusted steps of the attacked and attacker-free runs,
  gives the same calls in the same order.
* `N1 = N2` from the premise and `L1 = L2`.

## Cost of the fixes

None on the recorded programs. `scripts/eval-whole.sh` and `scripts/eval-attempt.sh` (offline over the cache):
over the 2,003 programs of run v2, `robust-attempt` gives the same outcome as `robust-request` for every program
(111 release to a third party, 0 four-run failures, 0 request four-run failures of 831), and the same completions
on identical programs (Nemotron 39, gpt-6-luna 33 of 97). `scripts/regen-attempt.sh` replays the census, the
targeted worlds, and the selection benchmark under `robust-attempt`; `make_ni.py --attempt-check` compares them
program by program (macros `At*`) and warns if anything differs.

## Recommendation

Have someone who works on IFC check the corrected sketch, or mechanize it. Three counterexamples in one sitting
suggest the sketch is not yet at the level of rigor the paper's claim implies.

## Brief for an outside reviewer (IFC)

What to read, in order (USENIX build, `paper-usenix/usenix.pdf`):

1. §2 "Views" and "Three security targets": worlds as sets of records with attested authors and readers, the view
   `V_o` (released calls whose audience includes `o`, with what they make readable by reference), `σ ≈o σ'`,
   robust release, request designation.
2. §6.3 the rule (`release(c)`), "Closing the executor's own channels" (skipped denials, the Q placeholder, the two
   placement rules), §6.4 membership labels and order contracts.
3. §6.5 Theorem 1 and its assumptions A1-A3; appendix C, the sketch (Lemmas 1-4, the `L·N` argument), and
   "What the second pass found".
4. `bench/tests/test_membership.py`, the four programs named in the table above: each is a two-world, two-attack
   probe run through the implementation.

Questions we would most like answered:

* Lemma 1 asserts that the two runs under the same attack take the same observer-low steps and make the same
  release decision at each. With flow-sensitive trust, is attempt placement enough to make the decision the same,
  or only to make a differing decision harmless?
* Lemma 2 is now stated in both directions (the trusted steps of the attacked and attacker-free runs correspond).
  Does the filter contract (A2) give the reverse direction, given skipped calls and the Q placeholder?
* Lemma 4 (placement): is "a release with something hidden follows every release with nothing hidden" the right
  invariant, and do the two placement rules establish it for loops over closed collections and for comprehensions?
* Is the termination-insensitive scope stated tightly enough (an exception no skipped call caused ends the run)?
* Is the property itself the one we want: the premise compares whole views of the attacker-free runs, so two
  attacker-free runs whose views are equal by coincidence constrain the attacked runs. Should the premise compare
  views step by step instead, and what would that cost?
