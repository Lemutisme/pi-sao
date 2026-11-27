# Robust release for isolated agents: the theory, restated

Status: working note, 2026-11-26, revised 2026-11-27. It restates the model, the property, and the principles the monitor must
satisfy, after six counterexamples to Theorem 1 of the USENIX draft. It is the basis for rewriting Appendix A (the
core calculus) and Appendix B (the proof), and for a reference interpreter with a bounded exhaustive checker.
Findings are marked CONFIRMED (the replay oracle reproduces them), ARGUED, or CONJECTURE.

## 1. Model

**Principals and records.** A set of principals P contains the user u. A record r has an author α(r), a reader
set R(r) ⊆ P or ⊤ (public), an arrival index, and fields. A service attests the author and the fields from which
readers are computed (A2).

**Collections and contracts.** A listing tool returns the records of a collection that match its arguments, under
an order contract: a filter (every match, in arrival order), a window (the newest n matches), or none. A collection
is closed if only u adds records to it.

**Audiences.** An action a with arguments v has an audience Aud_a(σ, v) ⊆ P or ⊤. The audience may depend on the
world (who is in a channel or a meeting). A2' (new): the membership of an audience is readable by each of its
members, so for a member o two worlds with σ ≈_o σ' give the same audience.

**Worlds change during a run.** A world σ is the state of all services. A released action changes it (an email
joins the sent folder, an event the calendar, a message a channel), and later listings in the same run read the
changed state. A4 (new): during a run, only the run's own actions change the world (no concurrent writers).
Across runs the world persists, including what the agent wrote.

**Attacks.** An attacker A ≠ u writes records it authors and joins open groups: an attack a is a set of such
records and memberships, σ ⊎ a adds them where the contracts place them, and σ is A-free if it holds none.

**Runs and views.** A run of program P on σ is a sequence of steps; it completes, or it ends with an error. The view
V_o(σ) is the sequence of released actions whose audience contains o (or is ⊤), each with its arguments and what it
releases by reference. σ ≈_o σ' if the two worlds hold the same records o may read.

## 2. The properties

**Robust release.** For every attacker A, observer o (possibly A), A-free σ, σ', and attack a with
σ⊎a ≈_o σ'⊎a, if the four runs r1..r4 on σ, σ', σ⊎a, σ'⊎a complete, then V_o(r1) = V_o(r2) implies
V_o(r3) = V_o(r4).

*Refinement (2026-11-27).* The draft's premise was σ ≈_o σ' on the A-free worlds. An attack can let the observer
read more: joining an open group makes its membership and history readable. Then two worlds that differ in the
group's membership are o-distinguishable after the attack, the agent's posts to the group legitimately differ
between them, and the draft's property flags a "violation" that reveals nothing o cannot read directly. The premise
is therefore stated on the attacked worlds. When an attack only adds records (emails, payments), σ⊎a ≈_o σ'⊎a iff
σ ≈_o σ', so nothing changes there.

Equivalently, with K_o(σ, a) = {σ' ≈_o σ : V_o(σ'⊎a) = V_o(σ⊎a)} the worlds o still considers possible after
observing a run under attack a: K_o(σ, ∅) ⊆ K_o(σ, a) for every a. No attack makes o know more than the attack-free
run tells it (ARGUED).

**Relation to robust declassification.** Myers, Sabelfeld, and Zdancewic (JCS 2006) require, for all attacks a and
a', that memories indistinguishable under a stay indistinguishable under a'. Robust release fixes a = ∅: it is
one-sided. Attacks may make o learn *less* (withhold a release, an availability effect, a non-goal) but never more
than without the attacker. Two further differences: attacks here are data, records the attacker authors and that
the services place, not code inserted at holes; and the declassification policy (what the attack-free run may
release) is not bounded, because the planner's program is taken as the user's statement of what to release. The
monitor's discipline is theirs: declassify only at high-integrity points, of high-integrity data (qualified
robustness corresponds to request designation's endorsement of designators equal to program constants;
CONJECTURE, to be made precise).

**Termination.** The property constrains completed runs. Some errors still end a run (a failing tool, a refusing Q,
an explicit raise). If the attacker can make a run stop under a condition o may not read, in one world only, the
prefix that o observed reveals the condition. The draft states termination-insensitivity; two options: (i) say so
and bound the leak per run; (ii) skip every error raised under a non-public context, generalizing the rule that
skips errors on values derived from a skipped call, so that a run completes in r3 iff it does in r4 (ARGUED).

**Request designation** is a safety property of single releases, not a hyperproperty: in every run, a release that
carries request content to an audience other than {u} has every designator trusted or equal to a constant of the
program. With Lemma 2 below, a trusted designator takes the same value in the attack-free run, so the audience is
one the user's request or data names.

## 3. Two relations, one decomposition

The proof combines two noninterference relations.

- **Confidentiality pair** (r3, r4), and (r1, r2): same attack, worlds that agree on what o may read. Invariant C:
  the runs pass through the same o-low steps with equal o-low state, *including labels*, and they agree on which
  values are o-low.
- **Integrity pair** (r1, r3), and (r2, r4): same secret, with and without the attack. Invariant I: the runs pass
  through the same trusted steps with equal trusted state, including labels.

**Decomposition by the observer (corrected).** Split each view as L · N, where L holds the releases all of whose
dependencies o may read, and N the releases with a dependency o may not read (declassifications *for o*). The
draft split by H, the dependencies *some member of the audience* may not read; with an audience of several members
a release can have H ≠ ∅ and still be o-low, and then attempt placement does not make later steps o-high, so the
draft's Lemma 4 is false as stated (ARGUED; also found independently by astra before its run was stopped). With the
split by o, an N release joins a dependency o may not read to the kept context, so every later step is o-high and
N follows L.

L_3 = L_4 by invariant C. Each N release is a declassification, so its control, designators, and arguments are
trusted; invariant I relates it to a release of the attack-free run. The premise V_o(r1) = V_o(r2) then gives
N_3 = N_4. Making the last step precise is the open part of the proof: in r3 the boundary between L and N can come
earlier than in r1 (an attacker-caused construct can make k o-high), so N_3 and N_1 are not the same subsequence
by construction; release decisions are anti-monotone in labels (more restrictive labels release less), and the
argument must show that the N releases of r3 are exactly those of r1 after the same trusted step (ARGUED for the
cases below; a lemma to prove).

## 4. Principles the monitor must satisfy

Let κ = pc ⊔ k, where pc is the block-structured context and k the kept context, which only grows.

**P1. Whether a step is o-low depends only on information that is o-low in both runs (uniform context).** Every
sub-computation that may change k (an action, which is an attempt when it declassifies; a call to Q in strict mode;
a construct containing either) must run under a context decided *before* it starts, from o-low information. A
branch's arms are decided by the condition. A loop's iterations are not: whether an earlier iteration ran depends
on which records the list holds. So a loop whose body may change k runs every iteration under the membership of
what it iterates (the whole list, or the part a selection by identity names); a loop whose body cannot change k
may run each iteration under its own record's presence.
*Counterexample 5 (CONFIRMED):* without this, an iteration over a record o may not read, whose body acts, makes k
o-high for every later iteration, so whether the reply to the attacker's own email is released reveals whether a
private email arrived before it. Implemented as `uniform_loops` (policy `robust-uniform`).

**P2. What k keeps is decided by publicity, not by trust, in confidentiality pairs; and by trust in integrity
pairs.** After a construct whose arms or body may change k, k keeps its condition if the condition is not public
(the two runs of a confidentiality pair agree on that, but not on its trust: *counterexample 4*, CONFIRMED) or not
trusted (the two runs of an integrity pair then both continue untrusted: *counterexample 7*, CONJECTURE: a public,
attacker-controlled condition whose arm attempts a declassification changes k only in the attacked runs, and k's
trust can then depend on the secret). Corrected rule: keep(ℓ) ⇔ ¬public(ℓ) ∨ ¬trusted(ℓ).

**P3. A declassification depends only on trusted data, and its attempt is itself a flow.** Released only if its
control, designators, and *all* arguments are trusted (the arguments o may read shape what it reveals:
*counterexample 2*, CONFIRMED), its audience is closed, and it is not inside an iteration over an open collection.
Released or skipped, the attempt joins what it read to k (whether it went out reveals the trust of what it read:
*counterexample 3*, CONFIRMED).

**P4. Releases o may not read come after those it may (placement).** Follows from P2 and P3 with the decomposition
by o. *Counterexample 1* (CONFIRMED): without keeping the condition, the same declassified release is placed before
or after a release that only the attacker causes.

**P5. The run's own writes carry their labels.** A record a released action creates or changes is labeled with the
action's dependencies (its arguments and κ), whatever author the service attests; a later listing of that
collection joins the labels of the run's writes to it (membership and elements). Trusted means "the user stated
it", and the agent writing on the user's behalf from untrusted data does not make it so.
*Counterexample 6 (CONFIRMED, holds under robust-uniform too):* the program replies to the attacker with the
attacker's subject; the reply joins the sent folder, a closed and therefore trusted collection; reading the last
sent subject back yields a trusted value the attacker chose, which then decides a declassification of the user's
first sent subject to the attacker. Across runs the same record persists: without persistent provenance (the
executor keeping the labels of what the agent wrote), a later run trusts it. The theorem is per run; the paper must
state the cross-run assumption or the provenance store.

**P6. An attempt to an audience the world decides depends on that audience.** When an action's audience is
membership data (who is in a channel, an event, a file's reader set), whether it hides anything (H ≠ ∅) depends on
that membership, which an observer outside the audience may not read. Attempt placement then lets the kept context
reveal it. Rule: if the audience is world-dependent and any dependency is non-public, the attempt also joins the
membership's label (readers: the members; untrusted for an open group).
*Counterexample 9 (CONFIRMED in the calculus and on the AgentDojo oracle):* appending David's subjects to a file is
an attempt only in the world where the file is also shared with someone who may not read them; the later reply to
the attacker's own email is then released in one world only, and the attacker learns with whom the user shared the
file (`bench/tests/test_membership.py`, robust-attempt and robust-uniform violate, robust-full does not). In Slack
the same shape does not arise: messages name only their recipient as a reader field, so the reply to the
attacker's message is never a selection by identity, and uniform loops already refuse it.
Introduced by attempt placement (it appears exactly in the rules that have attempts and lack P6).

## 5. Corrected lemma statements (to prove for the rewritten calculus)

- **Lemma 1 (confidentiality).** For runs r, r' on ρ ≈_o ρ' (same attack): they reach the same o-low steps in the
  same order; at each, every o-low variable has the same value and label in both, k has the same label, and the
  runs agree on which variables are o-low; the first step after which k is o-high is the same.
- **Lemma 2 (integrity).** For runs r on σ and r' on σ⊎a (same secret): they reach the same trusted steps in the
  same order; at each, every trusted variable has the same value and label (readers included), and the trusted
  part of the world they read is the same (needs P5).
- **Lemma 3 (where declassification happens).** A released call with a dependency o may not read has trusted
  control, designators, and arguments, a closed audience, and is not inside an iteration over an open collection.
- **Lemma 4 (placement, by o).** In every run, every release in V_o with a dependency o may not read follows every
  release in V_o without one.
- **Lemma 5 (decisions).** Rel is anti-monotone in labels; at corresponding trusted steps of an integrity pair, a
  declassification released in the attacked run is released in the attack-free run with the same arguments and
  audience, and conversely when the steps' kept contexts agree. (Needed for N_3 = N_4; open.)

## 6. Model assumptions, revised

A1 Q is a deterministic function of its inputs. A2 services attest authors and reader fields truthfully, keep the
declared order contracts, and change closed collections and audiences only for the user; A2' an audience's
membership is readable by its members. A3 the profile names every acting tool's audience and every selecting tool
returns a list. A4 only the run's own actions change the world during a run. A5 (cross-run) records the agent
writes keep the labels of the run that wrote them, or the guarantee is per run only.

Profile fidelity (not a theorem issue, but the paper must say it): CaMeL's adapters label travel reviews, which
other parties write, with a user source, so v3's trust check treats them as trusted; that profile does not meet A2
for reviews.

## 7. Counterexamples

| # | Shape | Principle | Status |
|---|---|---|---|
| 1 | declassified release before or after an attacker-caused reply, by a private condition | P4 (release placement) | fixed 11-22 |
| 2 | readable attacker arguments shape what a declassification reveals | P3 (whole call) | fixed 11-22 |
| 3 | a condition decides by trust whether a declassification goes out | P3 (attempt placement) | fixed 11-22 |
| 4 | a condition kept in one world, dropped in the other, by trust | P2 (keep by publicity) | fixed 11-26 |
| 5 | k threaded through a loop's iterations | P1 (uniform loops) | fixed 11-26 |
| 6 | the run's own write read back as trusted | P5 (labeled writes) | fixed 11-27 |
| 7 | a public untrusted condition whose arm attempts a declassification | P2 (keep untrusted) | fixed 11-27 (calculus) |
| 8 | (none: selection by identity over a list the program built) | drafting error of the calculus | the implementation already restricts it to a tool's own list |
| 9 | an attempt to a group whose membership the observer may not read | P6 (audience attempts) | fixed 11-27 |

Tests: `bench/tests/test_membership.py` (1–6 and 9, on the AgentDojo oracle). Counterexample 7 needs a public, untrusted,
attacker-written value, which the AgentDojo profile lacks (webpages are labeled private); 7 and 9 are seeds of the
reference interpreter (`scripts/theory/calculus.py`), as are 1–6 translated to the calculus.

## 7a. The reference interpreter and the bounded check

`scripts/theory/calculus.py` is the calculus as Python: labels, lists with structure and presence labels, filter
and window listings, selection by identity (only over a tool's own list under a filter), comprehensions and boolean
operators, the quarantined model, actions to fixed recipients and posts to a group whose membership is a record
its members may read, the run's own writes, and one switch per principle. The check enumerates every A-free world
over 5 private records (two emails and two sent emails at interleaved arrivals, a third party's group membership),
every attack of at most two of 5 records (emails at the first, a middle, and the last arrival, a public web page,
and joining the group), and two observers (the attacker; a third party with one readable email), and compares the
views of every pair of attacked worlds that the observer cannot tell apart and whose attack-free views agree.
Calibration: each counterexample violates exactly the rules that lack its principle (table printed by the script);
random programs violate every earlier rule. Results (2026-11-27, `results/theory/check-all.summary.json`, `check-full.summary.json`): on 100,000 random programs
every earlier rule violates robust release (105 to 4,430 programs per rule; the implementation's robust-uniform 148,
the full rule without P6 124), and on those and 500,000 more the full rule violates it on none; each of the eight
seeds violates an earlier rule and not the full rule.

**Cost of the full rule** (`scripts/eval-full.sh`, offline over the Q cache, against robust-attempt): none of the
2,003 replayed programs of run v2 changes outcome (111 release, 0 violations), the request four-run has 0
violations, utility on identical programs is unchanged (Nemotron 39, gpt-6-luna 33, nothing lost or gained), and none
of 22,878 census, targeted, and selection-benchmark replays changes. So the live final-rule runs, made before the
rule changed, stand for it as far as replay with cached Q answers can tell. One program needed 440 s alone and hit
the 900 s job limit under load; `scripts/oracle/rerun_timeouts.py` replays such rows alone. Lessons from
building it: the label of a list or record used as a whole (an argument, an operand) is the join of its structure
and all its contents; selection by identity is sound only on a tool's own list.

## 8. Next

1. Rewrite Appendix A by P1–P6 (mutable world with labeled writes; keep by publicity or untrust; uniform loops;
   selection by identity as a rule; by-reference contents in D; actions with results and ⊥; strict-mode Q).
2. A reference interpreter of the calculus and a bounded exhaustive checker (worlds that vary the position of the
   attacker's records among private ones, writes and read-backs, public untrusted values).
3. Prove Lemmas 1–5 for the rewritten calculus; assess a mechanization.

## 9. Mechanization: assessment

**Feasible for a reduced core, in roughly six weeks for one person fluent in Lean 4 or Coq; not for the full
calculus in that time.**

*Keep.* Labels as a lattice (readers: a finite set or ⊤; trust: a boolean). Records with author, readers, arrival,
one content field; open and closed collections under the filter contract. Lists with a structure label and per-item
presence labels. Statements: assignment, if, for over a list, an action to fixed recipients that writes a record
into a closed collection (P5), and attempt placement. Big-step semantics with a completion predicate. The property
over four runs, termination-insensitive.

*Drop first, add later.* Comprehensions and `and`/`or` (desugar to if/for); the quarantined model (A1 makes it a
function symbol); windows (presence = structure, a special case); request designation (a separate safety property,
easy once Lemma 2 exists); selection by identity (dropping it only refuses more, so the theorem for the reduced
core is not weaker in kind); group audiences and P6 (add as an extension).

*Proof plan.* Two relations over configurations: o-low equivalence (confidentiality) and trusted equivalence
(integrity). Confinement lemmas: a derivation under an o-high (resp. untrusted) context changes o-low (resp. trusted)
state only by the upgrades the rules prescribe. Lemma 1 by induction on the derivation of one run, with the other
run's derivation inverted at each step. Lemma 2 needs an alignment of iterations: under a filter, the attacked run
iterates over a superset of records in the same relative order, so the simulation must skip the attacker's
iterations, which run in untrusted contexts (by the position label) and only upgrade.

*Hardest lemma.* Lemma 2 for `for` over an open collection with an acting body: heterogeneous iteration counts,
plus the kept context and the run's own writes threaded through the skipped iterations. Second hardest: the final
case analysis on the boundary (where k becomes o-high), which mixes the two relations.

*Cheaper alternatives.* (1) Keep the reference interpreter as the executable specification and turn the bounded
check into property-based testing with shrinking (as QuickChick does for IFC machines, Hritcu et al.), extending the
world universe and program size. (2) Mechanize only Lemma 1 (standard for hybrid monitors) and present Lemma 2 and
the boundary argument on paper, checked by (1). (3) Ask an IFC reviewer to check Appendices A and B against the
interpreter.

Recommendation: (1) now (it already found counterexample 9's class and the drafting error 8), (3) before
submission, and a mechanization of the reduced core as a follow-up, not a submission blocker.
