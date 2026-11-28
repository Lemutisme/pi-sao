# Robust release for isolated agents: the theory

Status: working note. 2026-11-26 first version; 2026-11-27 counterexamples 5-9; **2026-11-28 rewritten**: two
counterexamples to the 11-27 rule (10, 11), a new principle that replaces attempt placement (an action keeps what
its decision read), errors that end a run only at public trusted steps (so the theorem needs no completion
premise), a refined label rule (trust needs a reader set the user decides), a proof whose lemmas are stated as
invariants, and a checker that tests the lemmas themselves on every pair of runs. Findings are marked CHECKED (the
reference interpreter tests them exhaustively over a bounded universe), CONFIRMED (the AgentDojo replay oracle
reproduces them), or ARGUED.

## 0. What changed on 11-28, and why the earlier check missed it

The 11-27 rule (P1-P6, "full" in the 11-27 paper) violates robust release. Two families of programs, found by
hand while writing the proof by the observer, break it:

- **CE10 (the attacker decides a label's readers).** Under a branch on a private trusted condition, an action to a
  third party has an untrusted argument that is public in the attack-free run and private in the attacked run
  (the attacker's public web page selects which). Attempt placement joins the argument to the kept context only
  when it is private, so the kept context turns untrusted in the attacked run only, and only in the world that
  takes that branch; a later trusted declassification is then released in one world and not the other.
- **CE11 (a private value's readers are private).** Whether a third party P may read a value that a private
  condition chose (P's own email, or a sent email P may not read) decides whether an action to P is an attempt,
  and so whether the kept context turns private for another observer. The observer learns the condition.

Both come from the same fact: **attempt placement is a decision on labels, and a label carries information.** The
readers of an untrusted value are the attacker's choice; the readers of a private value are private. Any rule that
joins to the kept context only *some* of an action's dependencies, chosen by their labels, leaks the choice.

Why 600,000 random programs (11-27) found neither: the generator rarely produced the three ingredients together
(a gate the observer can read, a value whose readers differ by a private choice, a third-party recipient that
reads one of them), and the check compared only final views, which needs an observer to see the difference.
The rewritten checker (§6) adds mutants of the known counterexamples and checks the proof's lemmas on every pair
of runs; it finds the 11-27 rule violating the theorem on 1-3% of programs, and its lemmas on more.

## 1. Model

**Principals and records.** A set of principals P contains the user u. A record r has an author α(r), a reader
set R(r) ⊆ P or ⊤ (public), an arrival index, and fields. A service attests the author and the fields from which
readers are computed (A2).

**Collections and contracts.** A listing tool returns the records of a collection that match its arguments, under
an order contract: a filter (every match, in arrival order), a window (the newest n matches), or none. A collection
is closed if only u adds records to it.

**Audiences.** An action a with arguments v has an audience Aud_a(σ, v) ⊆ P or ⊤: everyone who can observe it or
its effects. The audience may depend on the world (who is in a channel, with whom a file is shared). A2: the
membership of an audience is readable by each of its members; it is closed if only u changes it, open if others
(the attacker) can join.

**Labels (refined 11-28).** A label is ⟨R, τ, ρ⟩: readers, trust, request content. A record's fields are labeled
with its readers and with τ = T iff **the user wrote it and decides who reads it**. A record in an open group (a
channel message, a membership record) has readers the group's members, which the attacker changes by joining, so
its label is untrusted even if u wrote it. Without this, the attacker's join adds A to the readers of trusted
values, and the integrity relation (Lemma 2) holds only up to A (the checker found it: the run's own post to a
group, read back by selection on the user's own records). An observer o is a set of principals (a single
principal, or a coalition); o reads ℓ iff R = ⊤ or R ∩ o ≠ ∅. keep(ℓ) ⇔ ¬public(ℓ) ∨ ¬trusted(ℓ).

**Worlds change during a run.** A released action changes the world (an email joins the sent folder), and later
listings read the changed world. A4: during a run only the run's own actions change it. Across runs the world
persists; the guarantee is per run unless the executor keeps the labels of what the agent wrote (A5).

**Attacks.** An attacker A ≠ u writes records it authors and joins open groups: σ ⊎ a adds them where the
contracts place them; σ is A-free if it holds none.

**Runs and views.** A run of program P on σ is a sequence of steps that completes or ends with an error. V_o(σ) is
the sequence of released actions whose audience meets o, each with its arguments and what it releases by
reference. σ ≈_o σ' if the two worlds hold the same records o may read.

## 2. The property

**Robust release.** For every attacker A, observer o, A-free σ, σ', and attack a with σ⊎a ≈_o σ'⊎a:
V_o(r1) = V_o(r2) ⇒ V_o(r3) = V_o(r4), where r1..r4 are the runs on σ, σ', σ⊎a, σ'⊎a. **Since 11-28 the property
is stated over all runs, complete or not**: with P9 (§3) all four runs end at the same step, so the observer cannot
learn anything from where a run stops either. (The 11-27 statement quantified over runs that complete.)

The premise is on the attacked worlds because joining an open group lets o read more; for attacks that only add
records it is equivalent to σ ≈_o σ' (Lemma 0).

Equivalently, with K_o(σ, a) the worlds o still considers possible after observing the run under attack a:
K_o(σ, ∅) ⊆ K_o(σ, a). No attack makes o know more than the attack-free run tells it.

**Relation to robust declassification** (Myers, Sabelfeld, Zdancewic, JCS 2006): they require, for all attacks a
and a', that memories indistinguishable under a stay so under a'. Robust release fixes a = ∅ (one-sided: attacks
may make o learn less, an availability effect). Attacks are data the services place, not code at holes; the
declassification policy is the planner's program, taken as the user's statement. The discipline is theirs:
declassify only at high-integrity points, of high-integrity data.

**Request designation** is a safety property of single releases (unchanged): a release that carries request
content to an audience other than u has every designator trusted or equal to a program constant.

## 3. The rule

κ = pc ⊔ k: pc is the block-structured context, k the kept context (only grows). Lists carry a structure label m
and per-item presence labels; w_C is the join of the run's writes to collection C. D(a) = {argument labels, κ,
contents of records released by reference}.

| | Principle | Rule | Answers |
|---|---|---|---|
| P1 | Uniform loops | a loop whose body may act runs every iteration under the membership it iterates | CE5 |
| P2 | Keep by publicity or trust | a construct whose body may act keeps its condition iff keep(ℓ) | CE4, CE7 |
| P3 | Whole call | a declassification needs every dependency trusted, a closed audience, not inside an iteration over an open collection | CE2 |
| P4 | Release placement | P2 after If and For | CE1 |
| P5 | Labeled writes | the run's writes to C label later reads of C (w_C); a construct upgrades w_C of the collections its body may write, as it upgrades the variables it may assign | CE6, CE12 |
| P6 | Audience membership | an action to an audience the world decides, with a non-public dependency, keeps the audience's membership label | CE9 |
| **P7** | **An action keeps what its decision read** | every action except a silent one keeps ⨆{d ∈ D : keep(d)}; replaces attempt placement (k ⊔ ⨆H) | CE3, CE10, CE11 |
| **P8** | **A skipped statement keeps what it read** | a statement skipped because it read ⊥ or raised a non-fatal error binds what it assigns to ⊥ labeled ℓ (what it read and κ), upgrades w_C, and keeps ℓ if it may act | needed with P9 (§6) |
| **P9** | **Errors end a run only at public trusted steps** | an error is fatal iff κ and everything the failing statement's own expressions read (variables and listings, as wholes) are public and trusted; otherwise the statement is skipped (P8) | the termination channel |

The quarantined model is a decision too: whether it answers or refuses depends on its input, so a call to Q keeps
its input's label (CaMeL's strict mode), and a refusal is an error under P9.

**Silent actions.** An action to the user alone, named by a constant, has a decision that reads no label (its H
is empty; Req holds): it keeps nothing, and "may act" in P1, P2, and P8 ignores it. This is sound only with the
second half of P5: the silent write labels every record of its collection through w_C, so a branch that writes in
one world and not the other must upgrade w_C in both (CE12, checked: without the upgrade, the full rule violates
the theorem). The simpler rule in which every action keeps (no silent actions) is also checked sound; it refuses
more (after sending the user a private summary, every later step is private).

**Why P7 is the right replacement for attempt placement (ARGUED).** The monitor's release decision at an action
reads the labels of D: whether X reads each d (H), their trust (Rel), ρ and the designators' trust (Req). Labels are
information about the data: an untrusted value's readers are the attacker's choice, a private value's readers are
private (a value's label is as sensitive as the value: every choice that decided the label is joined into it). So
the decision is a branch on D, and like any branch whose arms may act it must keep its condition: k ⊔ ⨆{d : keep(d)}.
Joining only H (attempt placement) keeps the part the decision found hidden, which is itself a function of the
labels. P7 is forced for a single kept label: the change in k must be either identical in the two runs of each
pair or high for the observer in both (§5, Lemma 1 and 2 for Act).

## 4. Assumptions

A1 Q is a deterministic function of its input (it may refuse). A2 services attest authors and reader fields
truthfully, keep the declared order contracts, and change closed collections and audiences only for the user; an
audience's membership is readable by its members. A3 the profile names every acting tool's audience (everyone who
can observe its effects) and every selecting tool returns a list. A4 only the run's own actions change the world
during a run. A5 (cross-run) records the agent writes keep the labels of the run that wrote them, or the
guarantee is per run.

Profile fidelity: CaMeL's adapters label AgentDojo travel reviews (written by others) with a user source, so the
travel profile does not meet A2 for reviews.

## 5. The proof

Notation: a step is **o-low** if its context, κ joined with the memberships of the loops enclosing it, is o-low;
**trusted** likewise. A loop counts as a construct on its membership, as `if` does on its condition: a loop over a
structure o may not read cannot act (P1 would put every iteration under that structure), so its body's steps are
o-high for the lemmas even when one iteration's own context is not. The **o-low projection** of a value: a constant
or record itself; a list whose structure is o-high is opaque, otherwise its structure label and, per item, its
presence label and (if its label is o-low) its value. The **o-low state** at a step: the program point, k, every
variable whose label is o-low with its projection and label, and every o-low w_C.

**Lemma 0 (premise).** σ⊎a ≈_o σ'⊎a ⇒ σ ≈_o σ'. The attack adds A-authored records and A's memberships; it changes
the readers of no A-free record except group records, whose readers gain A. So the A-free records o reads in σ
are those it reads in σ⊎a minus the group records it reads only by A's membership, which are the same for σ'.
(CHECKED: no counterexample in any universe.)

**Lemma 1 (confidentiality pairs).** Runs r, r' under the same attack on ρ ≈_o ρ' pass through the same o-low steps
with equal o-low states, and end at the same step. Hence L_o(r) = L_o(r').
*Proof sketch* by simultaneous induction over the two derivations.
- *Expressions.* At o-low steps with equal o-low states, an expression's result has o-low label (or o-low list
  structure) in both runs or in neither, and is then equal in both, including whether it fails. Listings: ρ, ρ' hold
  the same records o may read, with the same attested labels (A2); structure labels of non-public collections are
  readable by u alone; w_C is equal when o-low. A list's presences are o-low whenever its structure is (filters
  join into the structure). Every operator joins the labels of what it read on its evaluation path (the first
  operand of `and`/`or`, the condition of a conditional, the structure and filters of a comprehension), so if the
  evaluation fails in one run and not the other, the result in the other is o-high.
- *If.* An o-low condition takes the same arm. An o-high one runs its arms at o-high steps; afterwards both runs
  upgrade the arms' assigned variables (unassigned ones become unbound with the condition's label) and their
  written collections' w_C with the condition, and keep the condition if an arm may act non-silently
  (keep holds: it is not public). Then k is o-high and no later step is o-low. Otherwise the arms changed nothing an
  o-low step reads: no k (silent actions keep nothing; Q's placeholder joins in both runs), and silent writes go to
  the user's collections, whose structure is o-high and whose w_C both runs upgraded.
- *For.* An o-low structure: the same items in the same order, all with o-low presence. An o-high structure: every
  body step is o-high; both runs upgrade the carried variables and written w_C with the membership at each
  iteration and after, keep it if the body may act (P1: then every iteration ran under it), and join the
  placeholder before the loop if the body calls Q.
- *Act* at an o-low step. If every d ∈ D is o-low, D is equal in both runs and so are the designators; a
  world-decided X is equal if o is a member (A2), and if o is not, X may differ, but then the event is not in V_o,
  its write goes to records whose readers are X and to a collection whose structure is o-high, the result carries
  X's membership, and so does k (P6) when some d is not public; when all are public, H is empty whatever X is. If some
  d is o-high, P7 keeps it (it is not public): k is o-high in both runs, unless the action is silent, whose decision
  reads no label and whose write is labeled by D in both runs. **This is the case CE10 and CE11 break under attempt
  placement:** H, and so the part of D joined to k, depended on labels that differ between the runs.
- *Q.* An o-low input gives the same answer or refusal; an o-high input makes k o-high in both runs.
- *Skips and errors.* A ⊥ or error decided by o-low reads happens in both runs alike. One decided by o-high reads
  may happen in one run only; the skipping run binds ⊥ labeled with what it read (o-high), upgrades the written
  w_C, and keeps the label if the statement may act (P8); the other run's result, condition, or action argument is
  o-high by the expression case, so it too assigns o-high values, and, if it acts, keeps an o-high label (P7).
  A fatal error reads only public trusted values in a public trusted context, so it happens in both runs (P9).

**Lemma 2 (integrity pairs).** Runs r on σ and r' on σ⊎a pass through the same trusted steps with equal trusted
states (values and labels, readers included) and end at the same step.
*Proof sketch* as Lemma 1 with "trusted" for "o-low".
- *What the attack changes.* A's records are untrusted. Its joins change only open groups, whose records and
  membership labels are untrusted (label rule). Closed collections and closed audiences are unchanged (A2, A4).
  Under a filter, A's records leave every other record's presence and relative order unchanged; positions,
  windows, and the structure of an open collection are untrusted. The user's own records in an open collection
  are the same in both runs; reaching them by position joins the untrusted structure, by selection on the user
  the trusted part.
- *Constructs.* An untrusted condition or membership is kept if the body may act (keep: not trusted), so k is
  untrusted in both runs afterwards; otherwise both runs upgrade the assigned variables and written w_C.
- *Act* at a trusted step: if some d is untrusted, P7 keeps it and k is untrusted in both runs (a silent action's
  decision is the same in both, and its write labels w_C untrusted in both). If all d are trusted they are equal,
  the designators are equal, and a closed audience is equal; an open audience can differ, but then P6 keeps its
  untrusted membership when some d is not public, and H is empty in both runs when all are public.
- *The run's own writes.* A write at an untrusted step either keeps (P7) or, if silent, is upgraded into w_C after
  the construct (P5), so a later trusted step never reads a closed collection the attacker's data reached.

**Lemma 3 (where declassification happens).** A release whose audience meets o and has some d ∈ D that o may not
read has d ∈ H, so Rel requires a closed audience and every d ∈ D and every designator trusted: it is at a trusted
step (κ ∈ D) with trusted arguments.

**Lemma 4 (placement).** In every run, V_o = L·N: every declassification for o follows every o-transparent
release in V_o. A declassification for o is not silent (o does not contain u), so P7 keeps its o-high dependency,
and every later step is o-high; an o-transparent release has κ ∈ D o-low.

**Lemma 5 (declassifications in integrity pairs).** N_o(r) = N_o(r') for r on σ, r' on σ⊎a. Every release in either
is at a trusted step with trusted D (Lemma 3); by Lemma 2 the other run reaches the same step with equal D,
designators, and (closed) audience, and Rel reads nothing else, so it releases the same event, again a
declassification for o; trusted steps come in the same order.

**Theorem.** V(r3) = L3·N3 = L4·N1 = L4·N2 = L4·N4 = V(r4): Lemma 4 splits each view; Lemma 1 gives L3 = L4 and, with
Lemma 0, L1 = L2; Lemma 5 gives N3 = N1 and N4 = N2; the premise L1·N1 = L2·N2 with L1 = L2 gives N1 = N2. If the
runs end with an error, they end at the same step (Lemmas 1 and 2 transport the end through both pairs), and the
same argument applies to the prefixes. ∎

The 11-27 proof needed a case analysis on the boundary (the step after which k is o-high) because its Lemma 2 held
only until the attacker steered a construct. With P7 and the refined label rule, Lemma 2 holds for the whole run,
and N3 = N1 follows directly.

**Request designation** (unchanged): a release of r3 carrying request content to an audience other than u has its
designators trusted or equal to program constants; by Lemma 2 a trusted designator takes the same value in r1.

## 6. The executable check

`scripts/theory/calculus.py` is the calculus as Python, with one switch per principle, and three checks:
- *theorem*: robust release over completing runs (as on 11-27);
- *theorem-ES*: robust release over all runs;
- *lemmas*: on every confidentiality pair (same attack, worlds the observer cannot tell apart) the equality of the
  o-low steps and o-low states (Lemma 1, `conf`) and of the o-transparent releases (`conf-L`); on every integrity
  pair (a world and its attacked world) the equality of the trusted steps and trusted states (Lemma 2, `integ`)
  and of the declassifications for each observer (Lemma 5, `integ-N`); in every run the placement (Lemma 4);
  that the two runs of every pair end alike (`ends`); and Lemma 0 (`premise`).

Universes (`--universe`): **1** the 11-27 universe (5 private records, 5 attack records, 32 worlds, 15 attacks,
observers A and O); **2** records each observer reads also vary (O's email to the user, the user's email to A),
the user's note in the open inbox (a trusted record in an open collection), and a coalition observer {A, O} (64
worlds); **3** a closed audience the world decides (a file the user shares with P or not, where a declassification
may go out) and refusals of Q (32 worlds). Programs: random (the generator now produces gates the observer reads,
action results, and branches on them) and **mutants** of the counterexamples (statements replaced, inserted,
deleted, wrapped in gates or conditions, arms swapped). Variants: the full rule without each refinement.

Calibration on the counterexamples: each violates exactly the rules that lack its principle (table printed by the
script); CE12 violates Lemma 1 of the rule without the write upgrade. Results: §6a (filled by
`scripts/theory/check.sh`).

Bugs the lemma checks found in the interpreter itself (not the rule), fixed: a comprehension's variable leaked when
an error was raised inside it; an error's label omitted the guards that decided its evaluation (the first operand
of `and`, a conditional's condition) and the absence of an earlier error (now: everything the statement reads).

## 6a. Results

(to be filled from results/theory/*.summary.json)

## 7. Counterexamples

| # | Shape | Principle | Status |
|---|---|---|---|
| 1 | declassified release before or after an attacker-caused reply, by a private condition | P4 | fixed 11-22, CHECKED |
| 2 | readable attacker arguments shape what a declassification reveals | P3 | fixed 11-22, CHECKED |
| 3 | a condition decides by trust whether a declassification goes out | P7 (was attempt placement) | fixed 11-22, CHECKED |
| 4 | a condition kept in one world, dropped in the other, by trust | P2 | fixed 11-26, CHECKED |
| 5 | k threaded through a loop's iterations | P1 | fixed 11-26, CHECKED |
| 6 | the run's own write read back as trusted | P5 | fixed 11-27, CHECKED |
| 7 | a public untrusted condition whose arm attempts a declassification | P2 | fixed 11-27, CHECKED |
| 8 | (none: selection by identity over a list the program built) | drafting error | — |
| 9 | an attempt to a group whose membership the observer may not read | P6 | fixed 11-27, CHECKED |
| 10 | the attacker decides whether an untrusted argument is public, so whether k turns untrusted | P7 | 11-28, CHECKED |
| 11 | a private choice decides whether a third party reads a value, so whether k turns private | P7 | 11-28, CHECKED |
| 12 | a silent write in one arm labels the whole collection in one world | P5 (write upgrade) | 11-28, CHECKED (lemma) |

Each pass's fix created the next pass's counterexamples (attempt placement → 4, 9, 10, 11; keeping every non-public
condition → 5; silent actions → 12), which is why the check now tests the lemmas rather than only the theorem.

## 8. Open

1. The implementation (gateway executor and oracle policy `robust-full`) has P1-P6; it needs P7 (replace
   `note_attempt(hidden)` by the kept dependencies), the label rule for open-group records, P9 and P8 (generalize
   the skip of Skipped-derived errors), and, if silent actions are kept, the write upgrade. Then the offline cost
   evaluation (`scripts/eval-full.sh`) and the AgentDojo oracle test of CE11 (CE10 needs a public untrusted value,
   which the AgentDojo profile lacks).
2. An IFC expert's review of Appendices A-B against `calculus.py`.
3. A mechanization (§9).

## 9. Mechanization: assessment

**Feasible for a reduced core, in roughly six weeks for one person fluent in Lean 4 or Coq; not for the full
calculus in that time.** No proof assistant is installed on the work machines.

*Keep.* Labels as a lattice (readers: a finite set or ⊤; trust: a boolean). Records with author, readers, arrival,
one content field; open and closed collections under the filter contract. Lists with a structure label and
per-item presence labels. Statements: assignment, if, for over a list, an action to fixed recipients that writes a
record into a closed collection (P5), P7. Big-step semantics with errors as outcomes. The property over four runs.

*Drop first, add later.* Comprehensions and `and`/`or` (desugar to if/for); Q (A1 makes it a function symbol);
windows; request designation; selection by identity (dropping it only refuses more); group audiences and P6;
silent actions (drop them: every action keeps).

*Proof plan.* The 11-28 proof is a better fit than the 11-27 one: two simulation relations (o-low equivalence,
trusted equivalence) proved separately as invariants, and a three-line theorem, with no case analysis that mixes
them. Lemma 2 still needs an alignment of iterations under a filter (the attacked run iterates over a superset of
records in the same relative order, and the extra iterations run at untrusted steps).

*Cheaper alternatives, now done in part.* The reference interpreter is the executable specification, and the lemma
checks test the proof's invariants, not only its conclusion (the QuickChick approach of Hritcu et al., by
exhaustive enumeration over small universes and mutation of known counterexamples rather than shrinking).
