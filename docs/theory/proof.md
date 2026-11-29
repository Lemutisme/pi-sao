# Robust release: the long-form proof

Status: 2026-11-28. The detailed proof behind Appendix B of the USENIX paper, for the rule of Appendix A as revised
on 11-28 (docs/theory/robust-release.md §3: P1-P9, every action keeping, the label rule for open groups).
Bracketed names refer to bounded checks of consequences of the lemmas. Section 6 of the theory note gives their
domains, including the difference between equal completion status and equal failure locations.
Where the argument is a routine induction the case is
stated, not belabored; the cases that past drafts got wrong are written out.

## 1. Definitions

**Labels.** ℓ = ⟨R, τ, ρ⟩ with R ⊆ P or R = ⊤, τ ∈ {T, U}, ρ ∈ {0, 1}; ⊔ is (∩ with ⊤ as unit, ∧, ∨). For an
observer o ⊆ P (a principal or a coalition), ℓ is *o-low* iff R = ⊤ or R ∩ o ≠ ∅; *trusted* iff τ = T;
keep(ℓ) ⇔ R ≠ ⊤ ∨ τ = U. Two facts used throughout:

- (L1) ⊔ is monotone in o-highness and in untrust: if ℓ is o-high (untrusted), so is ℓ ⊔ ℓ' for every ℓ'.
- (L2) An o-high label is not public, so keep holds of it; an untrusted label is kept too.

**Values.** A base value with its label; a record r (author, readers R(r), arrival, fields) with the label of the
access that produced it; a list ⟨items, m, π⃗⟩ with a structure label m, per-item presence labels π_i, and item labels;
⊥ (a refused action's result or a skipped statement's binding) with a label; *unbound*, with the label of the
construct that would have bound it. The label of a list used whole, whole(v), is m joined with every item's whole
label; of a record, its field's label.

**Configurations.** ⟨μ, σ, W, k⟩: memory, world, the run's write labels W(C) per collection, kept context. A step is
the execution of a statement at a program point under pc; its context is κ = pc ⊔ k, and its *enclosing context*
κ* = κ ⊔ (the memberships the enclosing loops iterate). A run is the sequence of steps from the start; it
*completes* or *fails* (a fatal error).

**Projections.** For a predicate low on labels (o-low, or trusted):
- proj(v) for a base value or record is v itself (a record with its write label);
- proj(⟨items, m, π⃗⟩) is HIGH if m is not low, else (m, [(π_i, item_i if low(item label) else HIGH)]_i);
- the *low state* at a step: the program point, k (if low), every variable x with low label and proj(μ(x)) ≠ HIGH,
  with its projection and label, and W(C) for each C with W(C) low.

A step is *low* if κ* is low. **[conf]** compares the low steps of two runs under o-low; **[integ]** under trusted.

**Pairs.** Fix A, o, A-free σ, σ', and a with σ⊎a ≈_o σ'⊎a. Confidentiality pairs: (r3, r4) and (r1, r2) (same
attack, worlds o cannot tell apart). Integrity pairs: (r1, r3) and (r2, r4) (same world, with and without a).

**Views.** V_o(r) is the sequence of released events whose audience meets o. An event is *o-transparent* if every
d ∈ D is o-low, a *declassification for o* otherwise. L_o(r), N_o(r): the subsequences of each kind.

## 2. Lemma 0 (the premise)

σ⊎a ≈_o σ'⊎a ⇒ σ ≈_o σ'. **[premise]**

The attack adds records A authors and memberships of A in open groups. For an A-free record r ∈ σ, R(r) in σ⊎a
equals R(r) in σ unless r is a group record, whose readers are the group's members and gain A. So for every A-free
record that is not a group record, o reads it in σ iff in σ⊎a; for a group record, o reads it in σ iff o ∩ members(σ)
≠ ∅, and members(σ⊎a) = members(σ) ∪ {A}. If o reads a group record in σ⊎a only because A ∈ o, then (A2) o reads
the group's membership in σ⊎a and σ'⊎a alike, so the members other than A agree, and so does o's reading in σ and σ'.
Hence the A-free records o reads in σ and in σ' coincide. ∎

## 3. Expressions

**Lemma E (expressions).** Let low be o-low or trusted. Let μ, μ' agree on low state, and let the worlds and write
labels agree on what low reads: for confidentiality, the two worlds hold the same o-readable records with the same
attested labels and the same o-low W(C); for integrity, the worlds differ by the attack and W agrees on trusted
entries. Let e be evaluated at a step whose κ* is low in both. Then:

(E1) the outcome of e (a value, a failure, or a ⊥-read) has a low label in both runs or in neither; for a list
result the "label" is its structure m;
(E2) if low, the outcomes are equal: the same value (projection) and label, or the same failure with the same label;
(E3) the label of a failure, or of a ⊥-read, includes the labels of everything the evaluation read up to it, and
the label of a value includes the labels of everything that decided which sub-expressions were evaluated.

*Proof.* Induction on e. Constants: CONST. Variables: low variables agree by assumption; a high variable yields a
high label in both; an unbound variable fails with the label of the construct that left it unbound (P9 binds it),
equal if low. `e.f`: the record's field label is lab(r) ⊔ W(coll) ⊔ written(r) ⊔ the access label (A2 for attested
fields), a failure on a non-record carries the access label. `e[i]`: item ⊔ m ⊔ access; an empty list fails with
m ⊔ access. `len(e)`: m ⊔ access. Operators join the whole labels of their operands. `and`/`or`: the second
operand is evaluated under the first's label (a failure there carries it), and the result carries every evaluated
operand. Conditional expression: the arm is evaluated under the condition's label. Comprehension: the filter of
item i is evaluated under m ⊔ π_i, its body under that and the filter; the result's structure is m joined with
every evaluated filter, each item's presence π_i ⊔ filter_i, each item's label its body label ⊔ presence.

Listings (confidentiality): under a filter, the two worlds hold the same o-readable records in the same relative
order; an o-readable record's presence is its own label, o-low, and equal; an o-high record's presence is o-high;
the structure of a non-public collection is readable by u alone, so for o ∌ u it is o-high and the list is opaque;
the web's structure and records are public and equal. Under a window, every presence is the structure. W(C) joins
into structure, presence, and fields alike, equal when low.

Listings (integrity): the attack adds A's records, whose presence and labels are untrusted; under a filter the other
records keep their presence (A2) and relative order; positions, windows, and an open collection's structure are
untrusted (τ(m) = T iff the collection is closed); a closed collection is the same in both runs (A2, A4), and so is a
part selected by identity on u (the attacker writes no record authored by u). A record in an open group is
untrusted (the label rule), so the readers the attacker adds by joining never change a trusted label.

(E3) holds by inspection of the cases: every case that can fail joins into the failure label what decided the
failure; every case that chooses a sub-expression joins the choice. ∎

**Corollary (opacity).** A list whose structure is low has every presence low: presences are joined into the
structure by filters, and the listings' presences are low when their structure is (both public, or both readable by u
alone). So a low-structured list has the same items in the same order in both runs.

## 4. Lemma 1 (confidentiality pairs)

**Statement.** Let r, r' run P under the same attack on worlds ρ, ρ' with ρ ≈_o ρ'. Then r and r' pass through the same
o-low steps, in the same order, with equal o-low states, and they end at the same step (both complete, or both fail
there). Hence L_o(r) = L_o(r'). **[conf, conf-L, ends]**

**Proof.** Induction on the derivation of r, with the derivation of r' inverted at each step, maintaining: at each
corresponding o-low step, the o-low states are equal. The invariant holds at the start (empty memory, k = PT, W
empty). Suppose it holds at an o-low step executing statement s.

*Skip and errors (P8, P9).* If s reads ⊥ or raises an error in r: by (E1-E3), the label ℓ of what it read (joined with
κ and, for errors, everything its own expressions read) is o-low in both runs or o-high in both. If o-low, r' does
the same and both skip identically, or both fail identically (fatal only if ℓ is public and trusted). If o-high, r' may
evaluate s normally; then the values r' assigns, the condition it branches on, or the arguments it acts on carry the
labels of what decided the difference (E3), which are o-high; r binds ⊥ with ℓ, upgrades W of what s may write with ℓ,
and keeps ℓ if s may act (P8); r' assigns o-high values, and if s acts it keeps an o-high dependency (P7) or, for a
branch, its o-high condition (P2). In both runs the variables s may assign become o-high, and if s may act k becomes
o-high, after which no later step is o-low (k only grows). A fatal error needs ℓ public and trusted, hence o-low, so it
happens in both runs.

*Asg.* By (E1-E2) the assigned value is o-low in both or o-high in both, and equal if o-low; κ is o-low and equal.

*Q.* The input's whole label ℓ is o-low in both (equal input, equal answer or refusal by A1) or o-high in both (k ⊔ ℓ
makes k o-high in both, and the output, labeled ⊒ ℓ, is o-high in both).

*If, o-low condition.* Equal condition value (E2), so both take the same arm; the arm's steps are o-low or not alike
(induction); after the construct, both upgrade the same variables and write labels with the same label and keep it
alike (keep reads an equal label).

*If, o-high condition ℓ.* Both runs run their arms at o-high steps (pc ⊒ ℓ). After the construct:
- both upgrade every variable either arm may assign with ℓ (binding unassigned ones as unbound with ℓ), and W(C) for
  every C either arm may write; these are o-high in both;
- if either arm may act, keep(ℓ) holds (L2), so k ⊒ ℓ in both: k is o-high and no later step is o-low;
- if either arm calls Q, both join the placeholder ⟨∅, U⟩;
- otherwise the arms changed nothing an o-low step reads: no action changed the world or k (there is none), Q's k ⊔ ℓ'
  inside an arm is followed by the placeholder in both, and every variable and write label they changed is upgraded.
So the o-low states after the construct are equal.

*For over a list with o-low structure* (and o-low iteration label): by opacity the two lists have the same items with
equal low presence, so the iterations correspond one to one; each iteration's context is pc ⊔ π_i ⊔ p (⊔ m if the body
may act), equal; induction over iterations, with the carried variables and write labels upgraded by m in both.

*For over a list with o-high structure m.* Every body step is o-high (κ* ⊒ m). If the body may act, P1 runs each
iteration under m, so every action in it keeps an o-high κ (P7), and after the loop k ⊒ m (keep, L2) in both, even if
one run iterates zero times. If not, the body changes no world and no k (Q: the placeholder is joined before the loop
in both); both upgrade the carried variables, the loop variable, and the written W(C) with m at each iteration and
after. A loop over a selection by identity uses the part's label for m; the same argument applies.

*Act (and post, share).* Let D be its dependencies (arguments, κ, referenced contents) and X its audience.
- If some d ∈ D is o-high: P7 joins d (L2: kept) into k in both runs (in r', the corresponding d' is o-high by E1), so
  after the action k is o-high in both and no later step is o-low. The event, if released, is in V_o only if o meets
  X; then d ∈ H and it is a declassification for o, not in L. The result is labeled ⊒ d, o-high in both.
- If every d ∈ D is o-low: D is equal in both runs (E2), and so are the designators. If X is fixed by the designators,
  X is equal; then H, Rel, the event, the write, the result, and k are equal. If the world decides X: when o meets X,
  o reads X's membership (A2) and the two worlds agree on it, so X is equal; when o meets neither X nor X', the event
  is in neither view, the written record's readers are X (resp. X') and its collection's structure is o-high, and:
  if some d is not public, P6 joins X's membership label (readers X, o-high) into k and into the result in both runs,
  so k is o-high afterwards; if every d is public, H is empty for every audience, Rel decides alike, and the result and
  k are equal. (This is the case attempt placement broke: with H joined instead of D, an o-high d's membership of H
  depended on X ⊆ R(d), which differs between the runs; CE11.)

*Termination.* Fatal errors happen in both runs at the same step (above); otherwise both complete.

The o-transparent releases are events at o-low steps (κ ∈ D is o-low), so they coincide. ∎

## 5. Lemma 2 (integrity pairs)

**Statement.** Let r run P on σ and r' on σ⊎a. Then r and r' pass through the same trusted steps, in the same order,
with equal trusted states (values and labels, readers included), and they end at the same step. **[integ, ends]**

**Proof.** As Lemma 1, with "trusted" for "o-low" and Lemma E's integrity case. The cases that differ:

*If on an untrusted condition ℓ.* The arms run at untrusted steps. Afterwards both runs upgrade what the arms may
assign and write; if an arm may act, keep(ℓ) holds (untrusted), so k is untrusted in both and no later step is
trusted; if an arm calls Q, both join the untrusted placeholder.

*For over an untrusted structure* (every open collection, every window, every part selected by a principal other
than u): the position label p = ⟨⊤, τ(m)⟩ is untrusted, so every iteration step is untrusted; afterwards as above.
The attacked run may iterate more often (A's records), at untrusted steps only.

*Act with an untrusted d ∈ D.* P7 joins d into k in both runs (the corresponding d' is untrusted too, E1), so k is
untrusted afterwards. Rel may decide differently (H depends on the readers of d, which the attacker chooses: CE10),
and so may the write; but every later step is untrusted, so no trusted step reads its effects.

*Act with every d trusted.* D is equal (readers included: the label rule makes every label whose readers the attack
can change untrusted), so are the designators. A closed audience is equal (A2: only u changes it). An open audience
(a group A can join) can differ; then H can differ only if some d is not public, and P6 joins the open (untrusted)
membership label into k and the result in both runs; if every d is public, H is empty for both audiences.

*The run's own writes.* A write at an untrusted step joins its untrusted κ into W(C); the action also kept κ (P7), so
k is untrusted afterwards. A write at a trusted step with trusted D is equal in both runs (above). So at trusted steps
W agrees on trusted entries, and a closed collection the attacker's data reached through the agent is never read as
trusted (CE6).

*Errors.* An error decided by untrusted reads is skipped (P9: kept), with the same effects as above.

*Identifiers.* A write changes more than its collection: services assign identifiers (arrival indices, IDs) from
counters that may span collections, so whether an earlier write happened shifts the identifier of a later write
elsewhere. This needs no separate case: an action whose occurrence differs between the runs of a pair is either
under a condition or iteration on a label that differs (kept by P2 if the body may act) or decided by a dependency
that differs (kept by P7), or skipped on a read that differs (kept by P8); in each case every later step is high
(untrusted), so no low (trusted) step reads a shifted identifier. The same holds in Lemma 1. (A rule that exempts
actions to the user alone from keeping, the silent variant, loses this and fails Lemma 2 in universe 3.) ∎

## 6. Lemmas 3-5 and the theorem

**Lemma 3 (where declassification happens).** A released declassification for o has some o-high d ∈ D; o meets X
and does not read d, so X does not read d and d ∈ H ≠ ∅; Rel then requires X closed, every d ∈ D ∪ Des trusted (the
whole call), and, through the position label, no enclosing iteration over an open collection. Since κ ∈ D, the step is
trusted.

**Lemma 4 (placement).** In every run, V_o = L_o · N_o. **[placement]** A declassification for o keeps its o-high d
(P7: every action keeps, L2), so every later step is o-high; an o-transparent event has κ ∈ D o-low. So no
o-transparent event follows a declassification for o.

**Lemma 5 (declassifications in integrity pairs).** N_o(r) = N_o(r') for r on σ, r' on σ⊎a. **[integ-N]** A
declassification for o in either run is at a trusted step with every d trusted (Lemma 3). By Lemma 2 the other run
reaches the same step, in the same order relative to the other trusted steps, with equal trusted state: equal D
(labels included), equal designators, the same closed audience. Rel reads only these, so the other run releases the
same event, and it is a declassification for o there too (the same o-high d). ∎

**Theorem (robust release, over all runs).** V_o(r3) = V_o(r4). **[theorem-ES]**

By Lemma 4, V_o(r_i) = L_i · N_i. By Lemma 1 on (r3, r4), L3 = L4. By Lemma 0, σ ≈_o σ', so Lemma 1 on (r1, r2) gives
L1 = L2; with the premise V_o(r1) = V_o(r2), N1 = N2 (V = L·N determines N once L is known). By Lemma 5, N3 = N1 and
N4 = N2. Hence V_o(r3) = L3 · N3 = L4 · N1 = L4 · N2 = L4 · N4 = V_o(r4). If a run fails, Lemmas 1 and 2 put the failure
at the same step of the other run of each pair, so all four runs end at corresponding steps and the equalities hold
for the prefixes. ∎

## 7. Where the earlier proofs failed

| Draft | Step that was wrong | Counterexample |
|---|---|---|
| 11-15 | Lemma 4 split by H, not by o | (astra, independently) |
| 11-22 | no release placement; no whole call; no attempt placement | 1, 2, 3 |
| 11-26 | keep by trust in confidentiality pairs; k threaded through iterations | 4, 5 |
| 11-27 | the run's writes read back as trusted; public untrusted conditions not kept; world-decided audiences | 6, 7, 9 |
| 11-27 (paper) | Lemma 1, case Act: "H is the same in both runs when o is in X" was stated, the case o ∉ X was not; Lemma 2, case Act: "the same attempts with the same H" is false when an untrusted d's readers differ | 10, 11 |
| 11-27 (paper) | the theorem's case analysis on the boundary assumed the boundary had the same trust in both runs of a confidentiality pair | (subsumed: no boundary in the 11-28 proof) |
| 11-27 (paper) | termination-insensitive: the end of a run was an unprotected observation | the termination test |
| implementation | uniform loops applied to `for` statements only, not to comprehensions whose elements act | 13 |

## 8. What the proof does not cover

Timing, resource exhaustion (job limits, step budgets), and the planner's choice of program (the program is taken as
the user's statement). Cross-run persistence of the agent's writes (A5). Profiles that do not meet A2 (travel
reviews). The implementation, which the oracle tests against the rule.

## 9. Machine-checked steps (2026-11-29)

`scripts/theory/ReleaseFacts.v` checks the following proof steps in Coq 8.20.1.
`trusted_filter_alignment` proves that insertion of untrusted rows into a stable listing preserves the exact
sequence of trusted matches, including duplicates. It assumes that old rows retain their order and that the
matching and trust predicates on each old row are unchanged. Applying this to a service still requires the
filter and label contracts. A newest-*n* window has a different contract.

`aligned_failure_site` proves that two traces have the same first fatal site (or both have none) if their ordered
projections of potentially fatal decisions agree. Each projected step includes its site and the public, trusted
inputs sufficient for a common fatality predicate. Each unprojected step must be nonfatal. The site type is a
parameter. The proof permits different numbers of unprojected steps. Connecting this result to P9 requires
deriving certification and equality of the decision projections from the evaluator, including expression failures.

`branching_error_site` proves the site equality directly for a read-only fragment of P9. Its syntax permits
arbitrary nesting of checks, sequences and conditionals. Each check or guard reads one immutable boolean input
which may be missing. Labels are fixed. An error at a public, trusted step with a public, trusted input ends
the run at that site. A sensitive error skips the statement. For any two worlds agreeing on public, trusted
inputs, including their absence, execution returns the same first fatal source site or completes in both.
The induction proves that every statement completes under a sensitive control context. Writes, computed labels,
loops, quarantined-model calls and actions still require a connection to the full evaluator.

`four_view_composition` proves the final implication for arbitrary finite event lists. Given placement in all
four runs, equality of the transparent prefixes in each confidentiality pair, and equality of the
declassification suffixes in each integrity pair, equality of the two clean views implies equality of the two
attacked views. The two pairs can split their views at different positions. Each premise remains an obligation
of the operational semantics, including for runs ending in an error.

### Multi-input expressions and first fatal sites

`scripts/theory/ExpressionErrors.v` extends the language of `branching_error_site`. An expression can read
several immutable inputs, apply a deterministic partial binary operator, or select one of two expressions.
Evaluation proceeds left to right. A missing input stops the expression immediately. An operator can also fail
after both operands succeed. Boolean `and` and `or` are the two usual short-circuit instances of selection.

- **Expression labels.** On success and failure, `exact_read_label` equates the boolean accumulated by the
  evaluator with the conjunction of labels projected along the actual read sequence, including the guard.
  `expression_agreement` shows that two worlds agreeing on visible cells have the same projected bit and, when
  it is true, equal results and read sequences. A cell includes its label and optional value. Hidden cell labels
  may differ across worlds.
- **Full joins.** `joined_expression_agreement` folds the source labels on those reads with the label join.
  The joined label has the same visibility in both worlds. If visible, the full labels, outcomes and reads agree.
  The lemma requires only that visibility of a join implies visibility of both operands. Different members of
  a coalition can read different operands, so the reverse implication would impose an extra assumption.
- **Fatality.** `EvaluatedReads` checks the control context and the evaluated dependencies. `StatementHeader`
  also checks all names in the statement's own expression, as the reference interpreter does for scalar inputs
  in `Run.header_label`. In both modes a successful branch passes the guard's actual label to its chosen body.
  A public guard can select a missing public value while an unevaluated arm names a sensitive input. The
  evaluated-read rule then stops at this statement. The header rule skips the error and can stop at a later site.
  `BoundaryExamples.header_changes_first_site` computes both outcomes on the same program.
- **Paired executions.** For each rule separately, `trace_certified` and `projected_decisions_agree` discharge
  the premises of `aligned_failure_site` from the evaluator. `confidentiality_failure_site` assumes equality
  of observer-visible cells and that the observer may read public inputs. `integrity_failure_site` assumes
  equality of trusted cells. Both conclude equal first fatal source sites or completion in both worlds for
  every finite program in the fragment. `single_input_conservative` recovers the earlier evaluator's outcome
  on every single-input program, in either control context and under either rule.

These results cover scalar inputs and pure expressions. Linking them to the executor still requires a simulation
for assignments, skipped bindings, collections and effects. The next proof obligation is a pair of related stores
after an assignment, including the case where evaluating its right-hand side fails and the result is skipped.

Run `scripts/theory/check-proofs.sh` with Coq 8.20.1 to compile both modules and kernel-check them in a fresh
directory. The kernel's context summary reports no axioms.
