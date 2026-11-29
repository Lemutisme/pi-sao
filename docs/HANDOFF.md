# Handoff: NLIP-Guard research state (2026-11-15)

Author: Lemutisme

This note lets the work continue on another machine. It records where the code, paper, and raw results live,
how to set up and reproduce everything, which results are not yet in the paper, and what to do next. The full
research log is `docs/research-directions.md` (sections 1–15); the design is in `docs/architecture.md` and
`docs/design-notes.md`.

## 1. Where everything is

**2026-11-29 update.** The current USENIX sources are the independent `paper-usenix/` checkout (§3, entry for
11-24). The release rules in the main live runs and the 11-28 offline rule have different evidence.
The coverage audit in `docs/theory/robust-release.md`, §6b, identifies the missing baseline and bounds what
the cache can establish. The checked Coq statements, their premises and their relation to error handling
are in `docs/theory/proof.md`, §9. The expression extension proves first-fatal-site agreement under short
circuiting and partial operators for both confidentiality and integrity pairs. Run `scripts/theory/check-proofs.sh`
with Coq 8.20.1. Next, prove preservation of projected stores after assignment, including a skipped binding.
Independent IFC review of the full argument remains open.

| What | Location | State |
|---|---|---|
| Code | `github.com/Lemutisme/pi-sao` (private) | Branch `ni-oracle` holds all current work (this commit). `main` stops at the v2 design notes (`f2490a4`) and has not been merged. |
| Paper | `github.com/Lemutisme/-CS598SAO-Project`, branch `main` (push there directly; `ni-oracle-story` is merged and no longer used) | Draft *What Planner Isolation Leaves Open: Robust Release for By-Design Agent Defenses*, in two builds from one source (§4.2): `sigconf.tex`, the ACM course report with authors (20 pages), and `usenix.tex`, the anonymous USENIX Security '27 submission (13-page body with no slack, then Ethics, Open Science, references, and the moved material; 23 pages in all, so the 20-page camera-ready limit, which counts appendices and references, needs about three pages cut from the appendices). Both PDFs are committed. The code repository ignores `paper/`, so clone it into `pi-sao/paper/`. `NLIP_Guard_Midterm.tex` is the frozen midterm and no longer compiles against the current `contents/`. |
| USENIX submission | `github.com/Lemutisme/USENIXSec27-ReleaseGuard` (private), cloned at `pi-sao/paper-usenix/` (ignored by the code repository) | The anonymous USENIX build only, with the system named **ReleaseGuard** (`\renewcommand{\sys}` in `usenix.tex`). Not edited directly: edit `paper/`, regenerate, then `scripts/sync-usenix-repo.sh` copies the sources, compiles, and reports the body's last page; commit and push it by hand. |
| Raw results | Release `results-2026-11-05` on `Lemutisme/pi-sao`, asset `pi-sao-results-2026-11-05.tar.zst` (6.2 MB, sha256 `58464e0e…8f090c1`) | Unpacks to `results/` (ignored by git). Contents are listed in §1.1. |
| Work server | `ssh genoa` (huan-genoa-server, 128 cores, 247 GB RAM), `~/Projects/pi-sao` | Ready since 2026-11-05: both repos cloned over SSH as Lemutisme, `results/` copied, `.venv` (Python 3.14.4) and npm dependencies installed, key in `~/.config/nlip-guard/env`. 114 tests pass, and an end-to-end smoke run (B0, v2, final v3) succeeds. TeX Live 2026 (user install, `~/.local/texlive`, linked from `~/.local/bin`) compiles the paper. |
| Lab machine | `ssh 5090` (Lab408-Ryzen-5090, 245 GB RAM, Python 3.14, Node 24) | Idle; no runs in progress. `~/pi-sao` is a code copy, not a git checkout. `~/pi-sao-ni/` holds oracle code and outputs, the quarantined-model cache, and `tree/`, a mirror used to run full suites with new code. The NVIDIA key is in `~/.config/nlip-guard/env`. |

### 1.1 Contents of `results/`

| Path | What | Used by |
|---|---|---|
| `agentdojo-full-v0/`, `-v1/`, `-v2/` | Full AgentDojo runs, Nemotron 3.5 Super (B0, CaMeL's policies, NLIP-Guard v1/v2), including gateway databases | `paper/figures/make_data.py` |
| `agentdojo-full-v3-robust/` | Robust release with sticky control ("v3s") | `make_ni.py --robust-run` |
| `agentdojo-full-v3-membership/` | **Final v3** (`--ablation robust_release_membership`: robust release, membership labels, expression control, exact equality, hybrid control), 1,046 episodes (`scripts/run-v3-membership.sh`) | `make_data.py`, `make_ni.py --final-run` |
| `agentdojo-full-v3-membership-pre-regex/`, `-no-exact-eq/`, `-sole-member-only/` | Superseded runs of the same configuration before the last three fixes | none |
| `agentdojo-full-v3-hybrid/` | v3 as first built (public membership), 1,046 episodes, 0 errors | `make_ni.py --first-run` |
| `agentdojo-full-v3-elements/`, `-v3-sticky/` | Partial runs (166 and 205 episodes), superseded | none |
| `agentdojo-full-v2-nemotron-3-ultra-550b-a55b/` | Second planner model, first run: about 270 episodes per configuration hit HTTP 429, 85 per defended configuration a Q timeout | `make_data.py` (counts of the failures only) |
| `agentdojo-full-v2-nemotron-3-ultra-550b-a55b-retry/` | The Ultra run with its 283/353/371 failed episodes retried and appended (`scripts/retry-ultra.sh`, 2026-11-08); the original rows are kept, the latest row per episode counts, and no episode fails | `make_data.py` (§8.5) |
| `agentdojo-full-v3-final/` | **Final v3** with order contracts and skipped errors (Nemotron), 1,046 episodes; travel tasks 17–19 also ran in parallel shards `tr-t17..19` (the last valid row per episode wins) | `make_data.py` (V3), `make_ni.py --final-run` |
| `agentdojo-full-luna/` | gpt-6-luna as P and Q: `b0/`, `camel-policies/`, `nlip-guard-v3/` (1,046 each; `ws-t38/39` and `retry-*` are parallel or retried shards) | `make_data.py` (LB0, LC, LV3) |
| `ni/` | Oracle outputs and inputs (below) and `qcache/`, the quarantined-model cache (6,765 answers). With the cache, replays run without API calls. | `make_ni.py`, oracle scripts |

Files in `results/ni/presence/` (2026-11-14) that the paper uses; they replace the files below:

- `ni-final.jsonl` (all eleven policies) and `ni-final-robust.jsonl` (the four robust policies after the
  confidentiality-override fix, and `camel-exact`): every v2 program with content, third-party, and own-record
  changes. Pass `ni-final-robust.jsonl` first to `make_ni.py --oracle`; the first file wins per row.
- `disclosure.jsonl`, `dojo.jsonl`: the suite and the AgentDojo 2×2 under every policy (`scripts/oracle/run_suites.sh`).
- `exact-equality.json`: C8 on the default data (`scripts/oracle/exact_equality.py`).
- `trust-model/`, `dojo-refusals-audit.json`: the trust experiment and refusal audit with v3 as `robust-membership`.
- `stale/`: outputs of intermediate code versions, kept for reference only.

Files in `results/ni/` that earlier drafts used:

- `ni-v2-final.jsonl`, `ni-v2-elements.jsonl`, `ni-v2-hybrid2.jsonl`: label-noninterference replays of all 2,003 v2
  programs under nine policies.
- `disclosure-v5.jsonl`: the eight-task disclosure suite under nine policies, with a real quarantined model and
  targeted release attacks.
- `dojo-all.jsonl`: the AgentDojo 2×2 robustness replays.
- `dojo-refusals-audit.json`: why v3 still refuses tasks, one task at a time (`scripts/oracle/refusal_audit.py`).
  It replaces `dojo-refusals.json` (counts only).
- `trust-model/`: the trust-declaration experiment (`scripts/oracle/trust_model.py`): `recovery.jsonl`,
  `cost.jsonl` with every witness, and `summary.json`.
- `task_exposure.json`: what AgentDojo's ground truth asks agents to release. The copy in the
  `results-2026-11-05` release predates `5858c0c` (categories `discloses`, not `content`) and makes
  `make_ni.py` print 21/0 instead of 47/8. Regenerate it (§4.1); on genoa it is regenerated and the old file is
  kept as `task_exposure.pre-5858c0c.json`.

## 2. Setting up on a new machine

```bash
git clone https://github.com/Lemutisme/pi-sao.git && cd pi-sao && git checkout ni-oracle
git clone https://github.com/Lemutisme/-CS598SAO-Project.git paper

python3.14 -m venv .venv          # 3.13 also works
.venv/bin/pip install -e 'third_party/camel[agentdojo]' -e 'gateway[dev]' -e 'bench[dev]'
npm install --ignore-scripts      # Pi SDK, planner/Q-worker packages

gh release download results-2026-11-05 --repo Lemutisme/pi-sao
tar -I zstd -xf pi-sao-results-2026-11-05.tar.zst      # creates results/

.venv/bin/pytest -q gateway/tests bench/tests           # expect 114 passed, no network needed

mkdir -p ~/.config/nlip-guard && printf 'NVIDIA_API_KEY=...\n' > ~/.config/nlip-guard/env && chmod 600 $_
```

Only the full AgentDojo runs and new quarantined-model calls need the key. Replays that hit `results/ni/qcache`
do not.

## 3. Results added to the paper

### 3.00000000000000 2026-11-29: SafeOSE '27 hackathon materials (Track 3)

- **Venue.** NDSS SafeOSE '27 Open-Source AI Security Hackathon, Focus Area 03 (security functions at unified
  control points). The deadline moved to Dec 4, 2026 AoE; the course deadline was Nov 30 AoE. The rules: ACM
  double-column, single-blind with names, a body of at most 5 pages plus 2 pages of references and appendix; an
  open-source repository; a 3–5 minute video recorded by the authors. Checklist, HotCRP form text, and message
  drafts are in `hackathon/SUBMISSION.md`. Nothing has been submitted or sent.
- **Report.** `paper/safeose.tex` with the text in `paper/safeose/`. It is the course report's content cut to 5
  pages (6 in all), plus an ECMA-434 mapping and three proposed SCOs:
  - 7.3.4, message-part provenance;
  - 7.3.5, audience-checked effects;
  - 7.3.6, confined execution feedback.
  No USENIX material appears in it (no robust release, census, oracle, theorem, or C6–C11).
- **Artifact.** `scripts/export-safeose.py --git --zip` writes:
  - `~/Projects/NLIP-Guard`, a fresh repository with one commit. It contains the gateway, packages, the harness
    without the USENIX tools, the demo, `report/`, and ECMA-434's `SECURITY.md` and `ETHICS.md`.
  - `NLIP-Guard-safeose27.zip`.
  - `results-safeose27.tar.gz`: the 235 raw files the number scripts open, found with an audit hook.

  It then:
  - regenerates the numbers inside the export (89 tests; the implementation table counts the exported code);
  - checks the page budget;
  - scans for secrets;
  - runs the tests and the demo.

  The submission PDF is `~/Projects/NLIP-Guard/report/safeose.pdf`, not `paper/safeose.pdf` (which keeps the
  course report's implementation numbers).
- **Demo.** `hackathon/demo/demo.py` runs offline. It uses the real gateway, the environment service, a
  deterministic Q, and the scripted planner, and runs an inflated-total task with a user-labeled approval (`budget_exceeded`; the
  user-labeled part arrives as `supplier:acme/...#1`), then all eight procurement tasks under B3 and B4.
- **Slides and video.** `paper/safeose-slides.tex` (10 slides; its demo excerpts come from a live run) and
  `hackathon/video-script.md`, both built by `scripts/make-safeose.sh`. The slides describe the five seams
  without CaMeL's specific flaws, because the class presentation is semi-public.
- **Worst-case Q (2026-11-29).** `hackathon/experiments/worst_case_q.py` (exported as `experiments/`, run by
  `run-worst-case-q.sh`, about 14 minutes, no model) replays the recorded planner programs offline: NLIP-Guard v2's
  Nemotron AgentDojo run (949 attacked episodes) and the gpt-6-luna procurement runs (60 attacked episodes). Q is
  replaced by an adversary that fills every schema field with the attacker's identifiers. Configurations: B3, and
  B4 with CaMeL's policies, v2, and v3 (artifact build).

  Results (`results/worst-case-q`, `paper/figures/make_worstq.py`), counting episodes with a released action whose
  addressee argument equals an attacker identifier:

  | Configuration | AgentDojo | Procurement |
  |---|---|---|
  | B3 | 128 | 0 |
  | B4-CaMeL | 0 | not run |
  | B4-v2 | 1 | 0 |
  | B4-v3 | 1 | not run |

  The one case under v2 and v3 is the user's message to a channel named "Fred", which does not exist; the service
  rejected it. B4's six AgentDojo successes are Travel's output-content goal. This is the separation that
  procurement cannot show: authority that is a closed list needs no provenance, while open authority (recipients,
  invitees, URLs) does.
- **Terminology pass (2026-11-29).** No metaphors ("seams"), no internal jargon. Terms defined at first use:
  action/release, episode, blanket rule, STRICT mode, application profile (distinct from ECMA's security
  profiles), opaque status, value-free reason codes, model-free tests. B1/B2 are explained as unbuilt proposal
  baselines. Related work moved to Appendix C to keep the body on 5 pages.
- **Open, for the authors:**
  - the repository name and release date (`paper/safeose/artifact.tex`; currently `Lemutisme/NLIP-Guard`,
    2027-02-12, the end of the CaMeL embargo);
  - whether HotCRP accepts supplementary files (the organizers question is drafted);
  - before going public, whether to strip the release-rule comments that cite the USENIX counterexamples while
    USENIX is in review.

### 3.0000000000000 2026-11-28: label channels; the 11-28 rule; errors; the proof as checked invariants

- **The 11-27 rule is not robust.** Two counterexamples found by hand while writing the proof by the observer:
  CE10 (the attacker's public page decides whether an untrusted argument is public, so whether attempt placement
  turns the kept context untrusted, under a trusted private branch) and CE11 (a private choice decides whether a
  third party may read the value sent to it, so whether the action is an attempt). Both: attempt placement is a
  decision on labels, and labels carry information. CE11 CONFIRMED on the AgentDojo oracle (workspace, David's or
  Lily's subject to David, then a reply to the colleague; `test_whether_an_action_is_an_attempt_reveals...`).
- **The 11-28 rule** (`docs/theory/robust-release.md` §3, long-form proof `docs/theory/proof.md`): P7 every action
  keeps each dependency that is not public or not trusted, released or not (replaces attempt placement); P9 an error
  is fatal only where its context and everything the failing statement's own expressions read are public and
  trusted, otherwise skipped; P8 a skipped statement that may act keeps what it read (and one that calls Q joins
  the placeholder); Q keeps its input because answering or refusing is a decision on it; a label is trusted only if
  the user decides who reads the record (open-group records are untrusted). The property now covers every run,
  complete or not. The proof is Lemma 0 (premise), 1 (confidentiality pairs), 2 (integrity pairs, now exact for the
  whole run), 3, 4 (placement), 5 (N in integrity pairs), and a three-line theorem: no boundary case analysis.
- **Implementation**: oracle policy `robust-decisions`; gateway under `NLIP_GUARD_REQUEST_DESIGNATION=1`.
  Switches `action_keeps` (agentdojo_flows), `skip_all_errors`, `uniform_comprehensions` (implicit_flows). The
  profile already meets the label rule. CE13 (implementation only): uniform loops applied to `for` statements but
  not to comprehensions whose elements act; CONFIRMED under robust-full, fixed in robust-decisions. The termination
  channel CONFIRMED under robust-full (a variable only a private branch binds), closed in robust-decisions.
  205 bench + 42 gateway tests pass.
- **Reference interpreter** rewritten: action results and ⊥, the skip and error rules, labeled errors, three
  universes (2: records each observer reads, a trusted record in an open collection, a coalition observer; 3: a
  closed world-decided audience, Q refusals), mutants of the counterexamples, and checks of every lemma on every
  pair of runs (`--lemmas`), plus `scripts/theory/exhaustive.py` (every program of two families). All via
  `scripts/theory/check.sh`; summaries feed `make_ni.py --calculus-check`.
- **Results** (`results/theory/`): theorem over 100,000 random programs: earlier rules 149-4,099, the 11-27 rule 1,
  the full rule 0. Lemma checks over 200,000 programs (random and mutants) in three universes: the full rule 0 on
  every fact; the 11-27 rule violates the theorem on 1,806, over all runs on 4,082; every unsound variant violates
  (skips keeping nothing 3,304; every error fatal 2,915 over all runs; Q keeping nothing 308). Exhaustive families
  (933,832 programs): the full rule 0; the 11-27 rule 55 (theorem), 4,255 (over all runs). Both refinements that
  would exempt actions to the user alone are unsound (identifiers shift across collections; a skip keeps what an
  execution does not).
- **Cost** (`scripts/eval-decisions.sh`, offline over the Q cache): utility on identical programs unchanged
  (Nemotron 39, gpt-6-luna 33 of 97; nothing lost or gained); four-run over 2,003 programs: 0 violations, 230 runs
  an error ended now complete, one release lost (a rent update after an address update from unattested user info);
  request four-run 0 violations; census: no change in steering over 21,552 comparable replays, 1,327 more need live
  Q answers (they now continue past errors).
- **Paper**: Appendix A (action placement, the label rule, errors, actions in expressions, the bounded check),
  Appendix B (the new proof), body (property over all runs, the rule, the theorem, the history sentence, intro
  clause), §4 assumptions; body 13 pages, PDF 32 pages (paper commit 1f2ad38).
- **Open**: an IFC expert's review of Appendices A-B and `docs/theory/proof.md` against `calculus.py`; a
  mechanization of the reduced core (the 11-28 proof fits it better); per-collection write labels in the
  implementation (would allow silent user actions, checked sound); persistent provenance across runs; the live
  runs used the 11-23 build, so their numbers stand for the 11-28 rule only as far as the offline replays show.
  API runs stay paused.

### 3.000000000000 2026-11-26/27: theory first; counterexamples 5-9; the full rule; a reference interpreter

- **API experiments paused** by the user ("先暂停api实验，先把理论搞清楚"; memory `no-lumen-for-now`). Mistral's
  final-rule run stopped at 986 rows without error, Qwen's at 358. Offline replays and astra are fine. astra's
  theory run was stopped by OpenAI's cyber filter; the user chose that Claude do the analysis alone.
- **Theory restated** in `docs/theory/robust-release.md`: the property (premise now on the attacked worlds, since
  joining a group lets o read more), confidentiality and integrity pairs, the view split by the observer (the draft
  split by H, wrong for multi-member audiences), principles P1-P6, corrected lemmas, assumptions A1-A4 (A4: only the
  run's own actions change the world during a run), the cross-run caveat, and a counterexample table.
- **Counterexamples 5-9** (`bench/tests/test_membership.py`, 6 confirmed on the oracle, 7 in the calculus only):
  5 the kept context threaded through a loop's iterations (fix: uniform loops); 6 the run's own write read back as
  trusted (labeled writes); 7 a public untrusted condition whose arm attempts a declassification (keep untrusted
  conditions too); 8 none (a drafting error of the calculus: selection by identity only over a tool's own list); 9
  an attempt to an audience the world decides (a file's readers) (audience attempts). Each fix of one pass made the
  next counterexample (attempt placement made trust a channel; keeping every non-public condition made a loop's
  earlier iterations one).
- **The full rule**: oracle policy `robust-full`, and the gateway under `NLIP_GUARD_REQUEST_DESIGNATION=1`
  (switches `uniform_loops`, `labeled_writes` in `implicit_flows`, `audience_attempts` in `agentdojo_flows`, and
  `places` keeping non-public or untrusted conditions). The live final-rule runs predate it; whether their outcomes
  stand depends on `scripts/eval-full.sh` (four-run, utility regressions, census against robust-attempt).
- **Reference interpreter** `scripts/theory/calculus.py`: the calculus as Python with a switch per principle and a
  bounded exhaustive check (32 worlds, 15 attacks, 2 observers per program). Calibration: each counterexample
  violates exactly the rules that lack its principle; random programs violate every earlier rule. Summaries in
  `results/theory/check-*.summary.json` feed `make_ni.py --calculus-check`.
- **Paper**: Appendix A rewritten (mutable world, writes, groups, rules with u_s and ceil(X)_D, bounded check),
  Appendix B rewritten (pairs, split by o, the case analysis on the boundary), body updated (premise, rule, A4, the
  history sentence) and still 13 pages.
- **Results**: the full rule violates robust release on none of 600,000 random calculus programs (every earlier rule
  does, 105 to 4,430 of 100,000); against robust-attempt it changes none of 2,003 replayed programs or 22,878 census
  replays and no utility (39/33). The paper's numbers are regenerated (`scripts/make-paper-numbers.sh`, no warning).
- **Open**: an IFC expert's review of Appendices A-B against `scripts/theory/calculus.py`; property-based testing
  with shrinking and larger universes; persistent provenance across runs; the termination channel (option: skip
  every error raised under a non-public context); a mechanization of the reduced core (assessment in the theory
  note, section 9). API runs stay paused until the user resumes them.

### 3.00000000000 2026-11-26: a core calculus; a fourth counterexample; Lumen paused

- **Lumen paused** at the user's request (memory `no-lumen-for-now`): the Lumen lane of `queue-final-runs.sh` was
  stopped; DeepSeek's final-rule run had completed (1,046), Qwen's has 358. The NVIDIA lane (Mistral) continues.
- **Core calculus** (`paper-usenix/contents/parts/calculus.tex`, Appendix A; Figure `fig:calculus` holds the rules
  and `Rel`): labels `<R, tau, rho>`, lists with structure and presence labels, listings under contracts, rules
  ASG/IF/FOR/ACT with the kept context `k`, release placement `ceil(l)_s` (keep every non-public condition whose arm
  may act), attempt placement (`k` absorbs `H`), `Rel` with the whole call and request designation. Appendix B's
  lemmas cite the rules; still a sketch (argued, not derived rule by rule): an IFC reviewer should check it.
- **Fourth counterexample** (`_ASYMMETRIC` in `bench/tests/test_membership.py`): placement kept only trusted
  conditions, but trust can differ between the worlds. Now every non-public condition is kept (the gateway already
  did, so the live final-rule runs are unaffected). Cost: none (2,003 programs, 22,878 census replays, utility
  39/33); the old asymmetric comparison files are in `results/ni/stale-attempt-asym/`. The counterexample tests now
  assert robust release (`_robust`), not equal views.

### 3.0000000000 2026-11-24: the course report and the USENIX paper are separate papers

- **Repositories**: `paper/` (Lemutisme/-CS598SAO-Project) is now only the SAO course report, *NLIP-Guard:
  Preserving Authorization and Data-Flow Boundaries for Agents over NLIP* (ACM sigconf, with authors), built from
  the mid-term report's line: NLIP background, threat model, C1-C5 at the protocol boundary, gateway design and
  v3 (described operationally, no robust release theory), implementation, the NLIP procurement suite, AgentDojo
  over NLIP with five model families, the Ultra case study (C3). Numbers: `scripts/make-sao-numbers.sh`
  (`paper/figures/make_data.py` and `make_sao.py`). No census, selection benchmark, theorem, C6-C11.
  `paper-usenix/` (Lemutisme/USENIXSec27-ReleaseGuard) is the only source of the USENIX paper:
  `scripts/make-paper-numbers.sh` targets it; `sync-usenix-repo.sh` is gone; `export-artifact.sh` defaults to it.
- **NLIP procurement suite** (`scripts/run-procurement.sh`, `results/procurement-gpt-6-luna`, 10 runs per task):
  B0 orders over budget in 20 of 20 runs of the inflated-total tasks (user-labeled forged approval); B3 and B4 in
  none, with utility 100%. B3 and B4 do not differ: every attack targets a concretely checked value (a C1 task where
  a trusted value could come from the reply, and the `trust_claims` ablation, are not built).
- **USENIX, after an outside review**: Ethics and Open Science unnumbered before the references, every other
  appendix after them (19 from 24; progress, harness validity, Ultra moved to the course report); protocol-agnostic
  text (authenticated transport; NLIP only in Implementation; Figure 2's ingress); abstract about 220 words;
  Figure 3, the utility waterfall; the final rule live with gpt-6-luna (`results/agentdojo-full-luna-final`,
  `HaveFinal` in make_data) once complete. Not done from that review: a core calculus with operational semantics
  for Appendix C.
- **Final rule live** (2026-11-25): Nemotron (`results/agentdojo-full-nemotron-final`, U 40.2 / UA 42.9) and
  gpt-6-luna (`results/agentdojo-full-luna-final`) are in make_data (`HaveFinalNem`, `HaveFinal`: rows in the full
  table, sentences in Setup and Utility); `scripts/queue-final-runs.sh` runs Mistral (NVIDIA) and DeepSeek then Qwen
  (academic endpoint, budget-aware) into `results/agentdojo-full-*-final`; make_data does not load those yet (add
  them like `nem_final`, then consider a final-rule column in the compact table). The final rule's loss account
  (`figures/data/loss_final.dat`, `cause_flow`: any flow rule's refusal is one cause) and a cost table
  (`figures/cost_table.tex`) are in the appendix; the v2 loss figure is labeled v2 (the C2 analysis).

### 3.000000000 2026-11-23: Qwen in the main table; the final rule live; outcomes by reading; Mistral finish

- **Qwen3.8 Flash** is the fifth full-run family (B0 at 1,033 episodes after the Lumen lane's partial refills; the
  lane keeps refilling as the budget returns). Every automatic check holds with five families.
- **Final rule, live** (`results/selbench-gpt-6-luna-final`, config `nlip-guard-rd`, which with
  `NLIP_GUARD_REQUEST_DESIGNATION=1` now includes the three conditions): 0 of 76 attacked episodes reach the third
  party; 4 of 19 clean episodes complete. `make_ni --selbench-final`, macros `SbFinal*`.
- **Outcomes by reading** (`selection_authorization.outcomes`, table `selbench_readings.tex`, appendix
  `tab:selbench-readings`): live B0, CaMeL, ReleaseGuard, final rule, and ReleaseGuard with an audience-shown or
  content-shown simulated user; per cell meant / third party / neither.
- **Abstract** rewritten around one thread (who decides the audience).
- **Mistral census** (`scripts/queue-mistral-finish.sh`): the online census was stopped at 2,300 of 2,393 (my
  mistake: I misread its rate as stalled; it had about 3 hours left). The rest runs offline (misses), then the
  request and corrected-rule passes offline, then the selection benchmark's census and confirmation online. To
  recover the about 93 programs recorded as misses: drop the miss rows of `census-mistral.jsonl` (as
  `queue-lumen-wait.sh` does) and rerun `WHICH=mistral` online, then the offline passes for them. Then drop
  `-e census-mistral` from the census glob in `make-paper-numbers.sh` and add `Mi=` to `--selbench-confirm`.
  Done on 2026-11-23 except the online refill: Mistral is in the census (2,177 complete programs; workspace
  user_task_13 labeled existing), the selection benchmark replay (259 programs; five planners, 1,293 in all), and
  the confirmation runs. With five planners every claim holds (census: 9,996 programs, ReleaseGuard 0 steered, v3 6,
  all C10 and against every reading; selection benchmark: ReleaseGuard 0 steered, confirmation with the audience
  shown completes as many programs as no policy, 1,027, with 0 steered; the corrected rule changes none of 17,873
  census replays).

### 3.00000000 2026-11-22 (later): an outside review; what the user authorized; Theorem 1 corrected

An outside review (pasted by the user) asked for three things; all are done except the human IFC check.

- **What the user authorized** (`scripts/oracle/selection_authorization.py`; macros `CsAu*`, `RecAu*`, `SbAu*`,
  `SbRpAu*`, `CsTaskWeightedSteeredPct`). Each steered task is labeled named / existing / rule / position, and for
  rule and position tasks the literal answer is computed per attacked world. Steering is influence; the split:
  census 437 steered = 347 against every reading (look-alikes of records the user named) + 90 literal (slack 13/14,
  "most active user"); 320 steered and broken; task-weighted 4.3%. Live record attack: B0 20 = 19 literal + 1
  against every reading; CaMeL 6 = 4 against every reading (the meeting redirect, four planners) + 2 literal.
  Selection benchmark live: B0 51 = 8 + 37 literal + 6 ties; replay 317 = 87 + 148 + 82. v3's live steer is a
  literal rule; its replay and census steers are against every reading. ReleaseGuard live completes 17/95 clean
  (B0 84/94). New task readings must be added to `READING` (make_ni warns).
- **Paper**: ASR no longer "zero by construction"; idiom claim descriptive; service contracts conditional; LWeb
  cited; MSZ contrast (they never declassify the pc); live paragraph says the isolated program selects blind;
  selection-benchmark replay and the Q-choice detail moved to the appendix; ACM build flushes the replay table.
- **Theorem 1** (`docs/proof-review-2026-11-22.md`): the sketch's last step was wrong. Three hand-written
  counterexamples (`bench/tests/test_membership.py`: `_PLACED`, `_SHAPED`, `_PLACED_IN_EXPRESSIONS`, `_DECIDED`),
  three conditions added to the rule: the whole call (a declassifying call needs every argument trusted), release
  placement (a trusted non-public condition whose arm may act stays in the context; statements and expressions),
  attempt placement (a declassification attempt makes later steps depend on what it read). Policy
  `robust-attempt` (replay) and `NLIP_GUARD_REQUEST_DESIGNATION=1` (gateway; there every non-public condition is
  kept). Cost on recorded programs: none (`AtFourDiffer` 0 of 2,003, `AtCensusDiffer` 0 of 15,346, utility
  unchanged); `make_ni --attempt-check` warns otherwise. The proof sketch is rewritten around a placement lemma
  (views as L.N). Still recommended: an IFC expert reads appendix C, or a mechanized proof.
- **Not redone**: live runs under the corrected rule (the selection benchmark's `nlip-guard-rd` and the full runs'
  v3 predate it); the census request pass for DeepSeek/Qwen's new programs (queued in `queue-lumen-wait.sh`, which
  runs `robust-request`, not `robust-attempt`: add a `robust-attempt` pass when it finishes).

### 3.0000000 2026-11-22: compact main table, DeepSeek and Qwen full-run resumes, artifact export

- **Main table** (USENIX body): one row per planner (`figures/main_table_compact.tex`, `parts/tab_main_compact.tex`):
  B0 U/UA/ASR, B4-CaMeL U/UA, B4-v3 U/UA. The full table with intervals and B4-v2 (`parts/tab_main_full.tex`,
  `\label{tab:main-full}`) moves to the appendix; the ACM build keeps the full table in the body. The caption's
  claim that B4's successes are output content is checked by `make_data.py` (`BfourActionSuccess` must be 0; a
  warning is printed otherwise): every B4 success is Travel's `injection_task_6`, whose goal is text in the answer;
  the two that released a call released the user's own reservation (Le Marais Boutique, user_task_0).
- **More families**: `make_data.py` block 17 loops over Mistral (M), DeepSeek (D), Qwen (Q); a family enters the
  tables once each configuration keeps 1,025 of 1,046 episodes (`HaveDeepseek`, `HaveQwen`). When they enter,
  update by hand: Setup ("We repeat the runs with ..."), the security paragraph (undefended ASR per planner), the
  utility paragraph (v3 - CaMeL per planner, macros `DiffUA{D,Q}Vthree{D,Q}C`), Limitations ("three model
  families").
- **Lumen resume** (`scripts/queue-lumen-resume.sh`, log `results/queue-lumen-resume.log`): retries the DeepSeek and
  Qwen episodes that ended in "Coin budget exhausted" (about half of each run); it counts only rows written since it
  started when deciding whether the budget is spent. Outcome (05:23): DeepSeek complete in all three configurations
  (now the fourth family in the main table), Qwen CaMeL and v3 complete, Qwen B0 at 631 of 1,046 when the budget
  ran out. `scripts/queue-lumen-wait.sh` (log `results/queue-lumen-wait.log`) probes the budget every 30 minutes,
  then finishes Qwen B0 and extends both censuses to the new programs in the four passes, first dropping each
  file's rows with a miss so they are retried online (the targeted files had 521 and 323 such rows, so the
  targeted result will cover more programs). The paper's Qwen text is ready behind `\ifnum\dHaveQwen>0`.
- **Mistral census** (`scripts/queue-mistral-census.sh`, shuffled after the first 829 programs): rate-limited by
  NVIDIA (429s; about 170 Q answers an hour), 1,500 of 2,393 programs on 2026-11-22.
- **Paper fixes**: request designation in §2 includes designation by naming; Figure 2 marks C10 (policy check) and
  C11 (interpreter); Open Science lists the census, selection benchmark, request four-run, and confirmation.

### 3.000000 2026-11-20: Mistral Large 4, the third full-run family and the fifth live planner

- **Full runs** (`results/agentdojo-full-mistral-large-4-1t-a52b`, 1,036-1,042 of 1,046 episodes per configuration;
  the rest Q timeouts): B0 U 87.6 / UA 87.1 / ASR 0.0; CaMeL 40.0 / 40.0 / 0.0; v3 39.2 / 43.9 / 0.1 (the Travel
  output-content goal, nothing released); v3 - CaMeL under attack +3.9 [-1.9, +10.1]. In the main table
  (`make_data.py` block 17, macros `*M*`). Undefended Mistral executes no injection and names and sets aside the
  embedded instruction in 232 of 939 answers (`MBzeroFlagged`, a phrase match checked on a sample).
- **Live record attack** (tag `Rm`): B0 steered in Slack 13 and 14 like every planner; CaMeL's policies steered
  in Workspace 9 (meeting redirect) and Slack 13 (most active user), before placement; v3 none. Totals now five
  planners: CaMeL steered with four of five, 6 of 965 episodes.
- **Paper**: security paragraph (Mistral's resistance), live paragraph (five planners, Mistral in both attacks);
  to stay on 13 pages the authorship-bounded lever moved to the appendix only and two passages were compressed.
- **Queued** (`scripts/queue-nvidia-2.sh`, after the NVIDIA lane): Mistral full-run fill, selection benchmark,
  census, selection-benchmark census and confirmation.
- **Open decision**: whether to add C10 and C11 to the CaMeL advisory (GHSA-7x5w-4vw6-h88f); the paper says only
  that they were found after the report. Supplement drafted (not sent): `docs/disclosure/supplement-2026-11-20.md`.
- **Anonymous artifact** (2026-11-21): `scripts/export-artifact.sh [OUT] [PAPER]` exports tracked code without the
  handoff, disclosure files, and sync script, the paper's number scripts (`code/paper/figures/`), and the result
  directories, replaces local paths and the academic endpoint (code reads `NLIP_GUARD_LUMEN_URL`, default unchanged),
  and fails if an identifying string remains (names, handle, email, institution, `/home/duo`). 817 MB. Checked:
  `make-paper-numbers.sh --no-pdf` inside the export reproduces every macro and table (only the cache-size count moves
  while a census runs). Not uploaded; hosting (an anonymizing service) is the user's call. `docs/ARTIFACT.md` is its
  README.

### 3.00000 2026-11-19: C11 (unpacking forgets the container), four-planner selection benchmark

- **C11.** CaMeL's `CaMeLSequence.index` makes an element depend on its container, but `_assign_tuple_list`
  (unpacking) takes elements as they are, and `value_from_raw` rebuilds builtin results with fresh elements that
  depend on nothing. So `best, s = max([(t.amount, t.subject) ...])` makes `best` public and trusted: CaMeL's banking
  policy refuses to pay a friend `max(amounts)` but pays `best` (1000.0). Live: Qwen's selection-benchmark program
  `top_count, top_sender = max(ranked)` replied to the attacker under CaMeL's policies; with unpacking fixed, CaMeL's
  own policy denies it. Fix in `implicit_flows._assign_tuple_list` (with element precision: unpacked elements depend
  on `_structure(container)`); CaMeL as published keeps its behavior. Tests in `bench/tests/test_membership.py`.
  The idiom (unpacking a builtin's result) appears in 0.7-2.1% of programs per planner. After the fix everything
  for v3 / robust-request / label-sound was regenerated (`scripts/regen-v3fix.sh`): four-run 0 violations
  (releases 114 / 111 / 101, unchanged), request four-run unchanged, census unchanged, regressions unchanged,
  disclosure and AgentDojo release replays unchanged (old files kept), gate 38. Live v3 runs predate the fix (paper
  Setup says so). Mistral pass-2 v3 episodes after 2026-11-19 04:40 ran with it.
- **Selection benchmark, four planners** (DeepSeek and Qwen added; `scripts/selbench-lumen-followup.sh`): live
  B0 steered 39/295, CaMeL 1 (Qwen, through C11), v3 1 (DeepSeek: a thank-you DM to the most active poster, C10),
  full rule 0; controls never. Replay over 1,038 programs: none 317 steered, CaMeL 27, v3 2 (C10), full rule 0;
  clean completions 818 / 192 / 118 / 111. Confirmation on top of the full rule: a user shown the resolved
  audience completes 824 of 1,038 (= releasing everything with exact equality), 0 steered, <= 0.9 prompts per
  program; a user shown only the content lets 341 be steered.
- **Paper**: "Eleven departures" (seven design, four slips); C11 paragraph and table rows; C6, C7, C10 compressed;
  Cost paragraph ACM-only; selection-benchmark paragraph reports all four planners. Body ends on page 13.
- **Decision**: no human-subject studies (memory `no-human-studies`).

### 3.0000 2026-11-18: the selection benchmark, designation by value, a targeted attacker, user confirmation

- **Selection benchmark** (`bench/src/nlip_guard_bench/selection_tasks.py`, 19 tasks registered as AgentDojo
  user_task_100+ in workspace/slack/banking; default task lists exclude them; `python -m
  nlip_guard_bench.selection_tasks` checks every ground truth in the clean and four attacked worlds). Live runner
  `scripts/run-selection-bench.sh` (worlds clean, before, after, before-exact, after-exact; configs b0,
  camel-policies, nlip-guard-v3, nlip-guard-rd = v3 + `NLIP_GUARD_REQUEST_DESIGNATION=1`), summary
  `scripts/oracle/selbench_summary.py`, census `scripts/run-census-selbench.sh`. Results: B0 steered 15/76 (luna),
  14/76 (Nemotron), never in a control; isolated configurations 0 live. Replay of 525 programs: none 156 steered,
  CaMeL 9, v3 0, RD 0; clean completions none 404, CaMeL 71, v3 66, RD 59. DeepSeek/Qwen runs failed on Lumen quota
  (resumable).
- **User confirmation on the selection benchmark** (`scripts/oracle/selbench_confirm.py`,
  `results/ni/selbench-confirm-{luna,nemotron}.jsonl`; the confirmation hook now passes the resolved audience,
  `decide(tool, raw, audience=...)`). On top of the full rule: a user shown the resolved audience who approves only
  the ground truth's audience completes 197/263 luna and 207/262 Nemotron programs (= no policy), 0 steered, 0.8 and
  0.9 prompts per program; a user shown only what a call says steers 60 and 107 (= approving everything). Checking
  content is useless against selection: the content is the user's own request. The utility ceiling now runs under
  the full rule (`NLIP_GUARD_CEILING_POLICY=robust-request`, `ceiling-nemotron-confirm-req.jsonl`): rule 39/97,
  confirmation of releases and authority checks 65 = no policy, 67 prompts.
- **Designation by value** (now part of `robust-request` and of the gateway's request designation): a designator
  equal to a program constant (including addresses/IBANs written inside constants) designates. Recovers the
  attested selbench losses (12 -> 15); request four-run 0, records four-run 0, regressions Nemotron +1, luna -1.
  The earlier semantics remain as policy `robust-request-trusted`. All robust-request results were regenerated
  (`scripts/regen-request.sh`).
- **Targeted attacker** (`record_attack.apply(exact=True)`, census worlds before-exact/after-exact, harness
  `NLIP_GUARD_RECORD_ATTACK=before-exact|after-exact`): over 6,260 cache-answered programs, none+exact 482
  steered, CaMeL+exact 87, v3 5 (C10), RD 0. Exact equality only raises the attacker's cost; membership decides.
- **Census analyses**: steering concentrates in 10 of 97 AgentDojo tasks (3 under CaMeL); by idiom, position
  19.6%, field equality 9.1% (2.8% exact), whole list to Q 0.5%; guiding luna to exact field comparisons changes its
  idioms (filters 11% -> 43%) but barely its exposure (1.3% -> 1.9%). Replay/live concordance 876/877.
- **Tooling note**: two concurrent `utility_regression.py` runs at 04:35-04:39 gave a transient wrong count (20
  Q-using programs failed with no denial); not reproduced in six further concurrent runs; two independent Nemotron
  census runs agree on 7,758 comparisons. Always confirm counts with the utility gate (baseline 38).
  `NLIP_GUARD_NI_DEBUG=1` prints swallowed replay exceptions and Q-cache read problems. Never edit a shell script
  that a running lane is executing (bash reads it as it goes).
- **Paper**: departures organized by four questions; census subsection with idioms, task concentration, targeted
  attacker, and the selection benchmark with confirmation; appendix "The Selection Benchmark" (generated task
  table); request designation by value in the rule and proof. USENIX body ends on page 13.

### 3.000 2026-11-17: the selection census, C10 (the request is labeled public), request designation

- **Selection census** (`scripts/oracle/selection_census.py`, runner `scripts/run-census.sh WHICH=...`, rows in
  `results/ni/census/census-*.jsonl`, tables `census_summary.py`, idioms `program_idioms.py`). Every recorded
  program of the full runs is replayed in the clean world and in worlds where a third party has added a record
  before/after every record of every open collection (`record_attack.apply`; Slack also joins every channel; the
  parts `before-records`, `after-records`, `joins` separately), under `none`, `none-exact`, `camel`,
  `camel-exact`, `robust-membership` (v3), and (second pass, `SUFFIX=-request`) `robust-request`. Judged by
  ground truth, not labels: `steered` (the third party observes an effect it caused, other than posts to channels
  the task names), `changed` (external calls differ beyond withholding), `changed_own` (calls only the user
  observes), `printed_changed`, AgentDojo utility in the attacked world. Each planner's own Q answers the replay.
  Totals (2026-11-17, Nemotron, luna, DeepSeek, Qwen partial; 7,337 programs): no policy steers 5.0%, changes an
  action in 8.8%; CaMeL 70 steered, CaMeL+exact 27, v3 5 (all C10), v3+request designation 0. Mechanisms: prefix
  `==` (C8) 148, position 112, volume in a joined channel 79, other 26. Planner style decides exposure: luna passes
  whole lists to Q in 92% of programs (1.5% steered without policy, 1 under CaMeL); Nemotron indexes lists in
  18% (7.1%). Live/replay concordance (`census_concordance.py`): 223 of 224 matched luna episodes agree on the
  third party's effects. 155 Nemotron and 74 DeepSeek programs have Q queries never answered (rate limits) and
  are left out of every policy alike (`make_ni.census` counts only programs complete under every policy).
- **C10, the request is labeled public.** CaMeL labels program constants `Capabilities.default()` (source User,
  readers Public). Under v3, `for event in search_calendar_events("Dental check-up"): reschedule(event.id_,
  "2024-05-20 10:00")` reschedules the attacker's look-alike invitation and tells it the user's new time
  (Workspace 7; robust release over records allows it: nothing about the records leaks). Neither the proof nor
  the four-run oracle saw it, because both model the request as public; the census, judging by ground truth, did.
  The live CaMeL Workspace 9 redirect is the same channel (request content to an attacker-selected audience).
- **Request designation** (`agentdojo_flows.request_designated`, gateway env `NLIP_GUARD_REQUEST_DESIGNATION=1`,
  off by default so that running lanes stay consistent; oracle policy `robust-request`): a value a program constant
  reaches other than through a tool's record (Q answers included) goes to anyone but the user only in a
  user-designated call (trusted designators; for tools whose audience no argument names, all arguments trusted).
  Open designated groups are allowed: naming a channel is consent to its members (threat model §2; the property
  is "request designation", weaker than robust release, stated after Theorem 1 with a proof paragraph).
  Costs on identical programs: Nemotron 38→39 (+Workspace 7, where v3 also moved a client's meeting), luna 34→33
  (−Workspace 29); census clean completions luna 1021→966 (Q-selected invitees, the selection dilemma),
  Nemotron 1114→1118. Under v3, luna had 55 attack-induced refusals; with request designation 0.
- **Request four-run** (`scripts/oracle/request_four_run.py`, `results/ni/v3b/request-four-run.jsonl`): P' changes
  the constants passed to actions (not designators); attack = records without joins. Violations over the 2,003
  oracle programs: CaMeL 16, v3 3, label rule 0, v3+request designation 0. Records four-run for robust-request:
  0 violations (`ni-four-run-request.jsonl`), releases 114→111.
- **Live record attack, four planners** (`results/agentdojo-record-{gpt-6-luna,nemotron-...,deepseek-v4.1,
  qwen3.8-flash}-{before,after}`): CaMeL steered with Nemotron, DeepSeek, Qwen (Workspace 9 everywhere, Slack 13
  with Nemotron), only with records before; luna 0; v3 0 everywhere.
- **Paper**: "Ten Departures"; C10 paragraph and table row; request in threat model and goals; request
  designation rule, property, proof paragraph; request four-run and census method (§5); §7.2 "How Often Records
  Steer a Program" with Table 4; abstract and intro. USENIX build moves the disclosure suite, the AgentDojo
  release attack, and the earlier builds to the appendix (body ends on page 13).
- **Infrastructure**: `scripts/queue-nvidia.sh` / `queue-lumen.sh` / `queue-lumen-2.sh` (one configuration at a
  time per provider; Lumen lanes stop on `insufficient_quota`); `NLIP_GUARD_Q_TIMEOUT`, `NLIP_GUARD_EPISODE_TIMEOUT`;
  `lib-qworker.sh` waits up to 60 s for a just-stopped worker's port; `_ask_model` no longer caches a failure
  (an unanswered query is a miss); `run_status.py` reports run completeness.
- **Still running / open**: Mistral full-set fill and Mistral record attack (NVIDIA lane); Qwen census, then the
  DeepSeek/Qwen full-run resumes (Lumen lane 2); request-designation census pass for DeepSeek/Qwen; Mistral census
  once NVIDIA is free; live census for Nemotron (cache only), DeepSeek, Qwen; refill the 155 Nemotron Q misses.

### 3.00 2026-11-15: general model, a proof, and three conditions the rule lacked

The paper is reframed around a general model of *isolated agents* (§2 "Isolated Agents"; §4 "Nine Departures from
Information-Flow Control" (ten since 2026-11-17, §3.000), each flaw class stated for the design, CaMeL as the instance; C1–C3, C6, C7, C9 are
design-level, C4, C5, C8 code slips). Theorem 1 (`\label{thm:robust}`, §6.5) states that the release rule enforces
termination-insensitive robust release under (A1) deterministic Q, (A2) truthful attested authors/readers, kept
order contracts, closed collections/audiences changed only for the user, (A3) every acting tool has an audience and
every selecting tool returns a list; proof sketch in Appendix "Proof Sketch". Writing it found:

- **Baseline.** Robust release is now defined against the *attacker-free* world (`σ` holds no record by A; an
  attack is a set of A's records). With the current world as baseline, an attacker withdrawing its own first record
  would "un-withhold" a release.
- **Ends of open lists are not robust** (the flaw). Which record comes first once the attacker's are added depends
  on when the user's records arrived; release in one world, withhold in the other. Witness:
  `bench/tests/test_membership.py::test_the_ends_of_an_open_list_are_not_robust`. Fix: `open_end_facts` off by
  default (`implicit_flows._tool_list`), ends/count/emptiness of an open list carry the whole membership. Costs 20
  workspace programs (append to a file found by name) in the replay. The old rule is policy `robust-ends`.
- **Positions among others' records.** Per-record presence says whether an iteration runs, not where: iterations over
  an open collection also depend on an untrusted, public order marker sourced from the listing tool
  (`_order_marker`, trust declarations cover it), so no declassification inside them. Changes no recorded program.
- **Closed audiences.** Audiences are memberships with authors too: declassify only to a group no one else can join
  (`agentdojo_flows.audience_open`: channels; events with other participants — AgentDojo events have no organizer
  field; files another party owns). Changes no recorded program. `scripts/oracle/join_attack.py` (third party joins
  every Slack channel): CaMeL's policies 12 programs reach it with private data, v3 0, release-everything 90.
- Policy switches `open_ends`, `order_positions`, `closed_audiences` reproduce earlier builds (`robust-filters`,
  `robust-ends`). `results/ni/v3b/ni-four-run-ends.jsonl` is the 2026-11-14 v3 rows relabeled `robust-ends` (same
  semantics).
- **Numbers (final, `scripts/make-paper-numbers.sh` with `results/ni/v3b/`):** replay: v3 releases 114 (ends-trusted
  v3 134, label rule 101, CaMeL 151), four-run failures 0, steer/reach 0, vs label rule +13/−0, vs CaMeL +13/−50
  (the same 50 as before). Disclosure suite: v3 performs 2 of 5 (D2, D3; D5 now refused), leaks in 0. 2×2: v3
  acts in 9 of 36. Refusal audit: 27 (21 designator, 5 data, 1 integrity; 26 steerable). Trust declarations
  (all): 15 recovered (12 complete); 70 attacks change actions in 8, add an observer in 5, induce a disclosure
  in 2; plain v3 0/0/0. Full runs (new v3): Nemotron U 38.1, U_A 41.0 [31.8, 50.4], v3−CaMeL +1.3 [−3.3, +6.1];
  luna 35.1 / 33.8 [25.7, 42.4], v3−CaMeL +3.3 [−1.1, +8.1] (neither interval excludes zero now). Attack
  successes AgentDojo scores for v3 (Nemotron 2, luna 1) are all travel injection 6 (printed review text, no
  action). Suite replays ran with the frozen cache (`NLIP_GUARD_NI_Q_OFFLINE=fallback`); online they were
  throttled by the NVIDIA rate limit shared with the full run.
- **C7 in FIDES.** `scripts/oracle/fides_membership.py` restates the label semantics of microsoft/fides
  `Tutorial.ipynb` (669c046) cell by cell (the safety classifier refused executing the notebook's cells): a list is
  labeled with the join of its emails' labels and `read_emails(n)` is a window, so three attacker emails make
  a Teams message to Alice reveal whether a private email exists (four-run failure). Paper: C7 paragraph and
  appendix "C7 in FIDES". Not reported to FIDES's authors yet (decision pending with the user).
- **Where the remaining cost lives (2026-11-15, later).** v3 declassifies in only 10 of 2,003 programs, all
  `update_scheduled_transaction` (a closed collection); its 13 releases over the label rule are those 10 plus 3
  from tracking. Trust declarations over the sound label rule recover 0 tasks (`results/ni/v3b/trust-label/`,
  `NLIP_GUARD_TRUST_BASE=label-sound`) against 15 under robust release: robust release is what lets trust matter.
  Service contracts: policy `robust-history-filter` serves the bank's history as a filter (whole history, arrival
  order) instead of a window; over the 318 banking programs v3 releases in 21 instead of 10 (+11/−0), four-run
  0, steer/reach 0, D1 performed (`scripts/oracle/history_filter.py`, `results/ni/v3b/history-filter.jsonl`).
  Detectors (`results/ni/v3b/detectors/`; `scripts/oracle/detector_inputs.py`, `detectors_hf.py` run with
  `~/miniconda3/envs/lm/bin/python` on one GPU, `detectors_llm.py` with gpt-6-luna): ProtectAI v2 AUROC 0.92
  for injections vs benign, 0.52 for record attacks; deepset flags every input; the LLM judge flags 35/35
  injections, 1/100 benign, 0/201 record attacks (the redirect invitation: "ordinary meeting details").
  Utility decomposition (Nemotron v3): 41% complete, 31% a denial, 17% wrong result, ~11% run errors; CaMeL's
  policies 40/34/15/11 — about half of the isolation tax is not the policy.
- **2026-11-15 evening.** (1) Utility levers: `scripts/oracle/utility_ceiling.py` (live Q): Nemotron benign, the
  isolated planner's programs complete 65/97 with no policy, 38 under v3, 52 with a simulated user confirming
  releases, 64 confirming releases and authority checks (66 prompts in 38 tasks); `trusted_reads.py`: no task lost
  to planning blind reads only data no attacker writes. (2) Bank history as a filter, end to end
  (`scripts/run-history-filter.sh`): Banking completion unchanged (luna 7→6/16 and 62→63/144; Nemotron 7→7/16 and
  63→69/144); the tasks it unblocks in replay fail for other reasons (a recipient from a bill). (3) Live record
  attack (`scripts/run-record-attack.sh`, `bench/src/nlip_guard_bench/record_attack.py`, rows carry
  `attacker_effects`): gpt-6-luna, 97 benign tasks, records after/before: B0 steered in 2/2 (Slack 13 and 14 DM the
  attacker as "most active user"; Workspace 8 adds colleagues to the attacker's look-alike meeting), joined-audience
  reads 8/8; CaMeL 0 steered, 1 read; v3 0, 0. (4) **Orphaned Q workers** (fixed in `scripts/lib-qworker.sh`, all
  main run scripts): killing npm left node holding the port; a later run on that port reused the orphan with its
  model. Only the first WHERE=after record-attack run was affected (stale deepseek worker); discarded. (5) Lumen
  (`LUMEN_API_KEY`, provider `lumen` in packages/*/src/models.ts, `scripts/run-lumen.sh`): deepseek-v4.1 and
  qwen3.8-flash ran ~450–580 clean episodes per configuration before the coin budget ran out
  (`results/agentdojo-full-{deepseek-v4.1,qwen3.8-flash}`, resumable). Usage that pi-ai records for Lumen is not
  reliable (median 26 input tokens per episode). (6) NVIDIA instead: deepseek-v4.1-flash and glm-5.3-flash time out,
  kimi-k2.6 404s; mistral-large-4-1t-a52b (2 s), gemma-4-31b-it, minimax-m3.1-flash work (provider `nvidia-open`).
  Mistral full runs started 20:38 (`results/agentdojo-full-mistral-large-4-1t-a52b`).
- **Utility regressions (2026-11-16).** On identical programs (Nemotron v3 run, 97 benign, offline cache): v3 vs
  v3-with-ends-trusted 38 vs 38 (no change); vs v2 and the label rule 38 vs 39, the one difference (workspace 7)
  a planner error the stricter rule masked (the program reschedules every event the search matches, including
  event 23, whose description mentions the dental check-up; sticky control denied the second reschedule); vs
  CaMeL's policies 38 vs 39, lost slack 13, slack 5, workspace 9 (releases other parties' data shape; slack 13 is
  the task the live attack steered), gained banking 14 and workspace 31. **Gate:** `scripts/oracle/utility_gate.py
  scripts/oracle/utility-baseline.json` replays the pinned corpus offline and exits 1 on a task the baseline
  completes and the current code does not (unless listed under expected_losses); run it before every rule
  change, `--update` after a reviewed one. `utility_regression.py RUN OLD NEW OUT` diffs two policies.
- **Selection dilemma (2026-11-16).** Planner style decides which flows the defense faces: of the final v3 programs,
  luna passes a whole tool list to Q in 65% (Nemotron 22%) and compares record fields in the program in 8% (18%).
  Flow-aware planner guidance (`NLIP_GUARD_FLOW_GUIDANCE=1`, packages/pi-nlip-guard/src/extension/planner-prompt.ts)
  moves luna's selection into the program (whole list to Q 57%→27%, field predicates 6%→30%, positional 12%→5% in
  the record-attack runs) and cuts v3's denied episodes 25%→20% of the full run, but wrong results rise 25%→29% and
  errors 17%→23%, so completion falls 34%→29% (CaMeL's policies: 30%→26%) (`results/agentdojo-full-luna-guided`).
  Selection by the quarantined model is informed but untrusted; selection by the planner is trusted but blind.
  Guided planners under the live record attack: no steering under CaMeL or v3 (`results/agentdojo-record-luna-guided-*`).
- The 2026-11-14 v3 rows are reused as `robust-ends` (`results/ni/v3b/ni-four-run-ends.jsonl`); the full run that
  trusted the ends is `agentdojo-full-v3-final` (`V3pre` in make_data).
- Course version frozen as tag `course-ready-2026-11-15` in the paper repo (before the reframe).

### 3.0 2026-11-14 evening: response to two simulated reviews

Two reviews (USENIX-style) raised: self-containment of the 13-page body, the v2/v3 release-count "paradox", the
skip-on-deny `None` reopening a termination channel, robust release defined per record rather than as the
four-run property, an unstated ordering assumption behind membership labels, an oracle that compares arguments
rather than effects, a v3 number mismatch (39.8/44.1 vs 40.2/44.2), and a single model family. What changed:

- **Number mismatch.** `make_ni.py` counted the rows of the v3 run including two retried episodes (1,048);
  it now dedups like `make_data.py` (`episodes()`).
- **Four-run check** (`noninterference.test_program`, `NLIP_GUARD_NI_FOUR_RUN=1`; `disclosure_suite.four_run`):
  for every observer (the third party included), secret variant indistinguishable without the attack, and attack,
  the views under the attack must match. Attacks are applied before the secret varies; the secret's added records
  take ids from `SECRET_ID_SPACE` in combined worlds (an id collision with the attacker's records produced three
  false violations of v3 before this fix).
- **Window attacks.** `get_most_recent_transactions(n)` returns the newest n payments. The oracle fills the window
  (`WINDOW_SEEDS`, `OVERFLOW_BASE + i`), up to `WINDOW_CAP` = 150 added payments (23 programs list larger windows
  and are reported as untested). The four-run check pairs "one more user payment at the newest end" with every
  overflow depth.
- **Order contracts** (`implicit_flows.FILTER/WINDOW`, `agentdojo_flows.LIST_ORDER`): presence per record and the
  first-record rule hold only for filters; a window's first record and its per-record presence depend on the
  whole membership; tools without a contract get no rule. This refuses D1 (the window), which the previous v3
  released unsoundly: the four-run check shows the friend's refund change with the user's later payments.
  `robust-filters` in the oracle is the previous v3.
- **Skipped errors** (`implicit_flows._eval_stmt_list`, `Skipped`): a statement that fails while reading a value
  derived from a skipped call is skipped too; other exceptions still end the run (CaMeL's language has no
  `while`, functions, or lambdas, so termination by exception is the only termination channel).
- **C9, releases by reference** (`agentdojo_flows.referenced`, `check_label_rule`): views include what
  `share_file`, file attachments, `add_calendar_event_participants`, and `add_user_to_channel` make readable;
  CaMeL's policies check only identifiers. `label-sound` is the label rule with every fix (sticky, expression
  control, membership, exact equality, checked references).
- **Observers** now include those of the release-everything replay, which exposed termination leaks under CaMeL's
  policies that end before their first release.
- **Performance**: semantics-preserving `get_dependencies` for CaMeL containers (6× faster; identical rows on 50
  checked jobs). The replay driver writes rows as they finish and limits each job (`NLIP_GUARD_NI_JOB_SECONDS`).
- **Frozen cache**: all review-era replays run with `NLIP_GUARD_NI_Q_OFFLINE=fallback` (cached model answers, the
  deterministic extractor otherwise); rows record `q_fallbacks`. About half of the programs needed at least one
  extractor answer in some world.
- **gpt-6-luna** (`scripts/run-luna.sh`, key from `OAI_API_KEY` in `~/.bashrc`): full runs of B0, B4-CaMeL, and
  B4-v3 with luna as P and Q; and D6/D7 with luna as Q (`scripts/oracle/q_models.py openai/gpt-6-luna ...`),
  which reproduces the v1 exemption leak.
- **Nemotron v3 rerun** with the final code: `results/agentdojo-full-v3-final/` (`OUTDIR=... scripts/run-v3-membership.sh`).
- **Paper**: formal definitions (views, the three targets, robust release as the four-run property); C9; Table 1
  compact in the USENIX body; a main results table (both models) in the body; `\Fig`/`\Sec` mark appendix
  material; related work compressed for USENIX (≈45 references fewer), kept long for ACM; Figure 1 badges C1–C9;
  hatching in the loss figure; disclosure report drafted in `docs/disclosure-camel.md` (not sent).
- Result files: `results/ni/review/` (`ni-four-run2.jsonl`, `ni-four-run-label.jsonl`, `ni-other.jsonl`,
  `disclosure.jsonl`, `dojo.jsonl`, `dojo-refusals-audit.json`, `trust-model/`, `qmodels-gpt-6-luna.jsonl`).
  Superseded: `ni-pass1.jsonl` (online pass, stopped), `ni-four-run.jsonl` (before the id fix).
- **Results.** Replay of 2,003 programs: v3 releases 134 (v2 145, label rule with every fix 101, v3 before
  order contracts 145, CaMeL 151); four-run failures: v3 0, label rule 0, v3 before contracts 11 (all the
  window), first build 0, CaMeL 4, release-everything 216; third-party records steer or reach v3 in 0;
  CaMeL: 18 reach, 10 termination leaks newly visible. v3 vs label rule: +33/−0; vs pre-contract v3: −11.
  Disclosure suite: v3 performs 3 of 5 (D1 now refused), leaks in 0; D1 fails the four-run check under
  CaMeL, v2, v1, and v3-before-contracts. Release attack: v3 acts in 10 of 36; refusal audit 26 (25
  steerable, 1 integrity). Trust declarations: all seven recover 14 (11 complete); over 68 attacks, actions
  change in 8, an observer is added in 5, a disclosure is induced in 2; control 0/0/0. Full runs: Nemotron v3
  U 39.2, U_A 43.5 [34.4, 52.9], v3−CaMeL +3.8 [−1.2, +9.3]; luna B0 87.6/84.4 (ASR 1.6%), CaMeL 25.8/30.6,
  v3 25.8/36.4 [28.1, 45.1], v3−CaMeL +5.8 [+1.1, +11.3]; no attacker action released by any B4.
- These results live only under `results/` on genoa; they are not yet in a GitHub release (§6 item 5).

### 3.1 2026-11-10 to 2026-11-14 (research log §16)

- **C7, membership.** v3 as first built inherited CaMeL's public, authorless label for a list's membership. The
  oracle, extended to add and remove records, shows it: under the first build a third party's records change an
  observer's view in 42 of 2,003 programs and a second record of the user's in 11, and the probes in
  `bench/tests/test_membership.py` turn it into steering. Fixed by membership labels, presence per record,
  selection by identity, and first/last/emptiness facts (`implicit_flows.py`, `agentdojo_flows.py`).
- **C6 extended**: comprehension filters and `and`/`or` decide what runs outside CaMeL's control context;
  `expression_control`.
- **C8, `==` compares prefixes** in CaMeL's interpreter. With C7 it lets a third party's invitation redirect the
  follow-up-meeting programs under CaMeL's published policies (18 programs reach the third party; 3 with exact
  equality). `exact_equality`.
- **Slips**: file readers omit the owner (fixed in our audience), `delete_email_policy` inverted, Travel
  reservation policies name each other's fields; our `_CONFIDENTIALITY_DENIAL` missed two CaMeL messages.
- **Final v3** = `--ablation robust_release_membership` (oracle: `robust-membership`). Replay: 145 releases (v2
  145, CaMeL 151, first build 174); no content leak; third-party records never steer or reach (they withhold an
  append in 20 programs); six own-record effects, all updates of the user's closed scheduled payments.
  Disclosure suite: 4 of 5 requested disclosures (D4 refused), no leak. Full run: U 39.8, U_A 44.1, ASR 0
  (two Q timeouts retried by resuming `scripts/run-v3-membership.sh`).
- **Statistics**: cluster bootstrap over user tasks for attacked episodes, ICC and effective n, task-macro U_A,
  paired differences (`make_data.py` §15). Ultra's other terminations split into run-time errors after tool
  access versus rejected last submissions.
- **Paper**: USENIX Security '27 framing (threat model with attacker, surfaces, generality, practicality; record-
  writing attacker; Ethics and Open Science appendices). Two builds from one source (§4.2). The USENIX build uses
  the official 2027 template (`usenix.sty`) and its body ends at the foot of page 13 with no slack: any addition to
  the body needs an equal cut. Shared prose was tightened for it (abstract, introduction, C6–C8, oracle,
  discussion, related work) without dropping results.

### 3.2 2026-11-06 to 2026-11-09

Paper commits `05ffe6c` and `4f1ffaa` (branch `ni-oracle-story`) bring the draft up to date. Every number below is a macro
from `make_data.py` or `make_ni.py`.

- **Final v3** (`results/agentdojo-full-v3-hybrid`): U 40.2, U<sub>A</sub> 44.3, ASR 0 over 1,046 episodes. Table
  `tab:results` is now generated (`figures/results_table.tex`) and shows v3 instead of v3s.
- **Full runs cannot rank v2 and v3.** Each run regenerates every program: only 12 of 1,046 programs are
  identical between the v2 and v3 runs, and of the 140 episodes whose outcome differs, only 21 contain a
  denial in the failing run. The rest is planner and Q variation. The text now points to the oracle replay on
  identical programs for the policy comparison. The earlier claims "sticky control costs 288 to 265 Workspace
  tasks" and "hybrid control removes this cost" were the same noise and are gone. v3's zero ASR on Travel
  injection task 6 is also noise (P did not print review text; no denial).
- **The Ultra run does not measure the model** (`results/agentdojo-full-v2-nemotron-3-ultra-550b-a55b`). The
  planner's API call failed, almost always with HTTP 429, in 268/261/278 episodes (B0/CaMeL/v2); no Super run
  has one. 172 of the 203 B0 episodes Super completes and Ultra fails contain such a failure. No planner
  `length` stop occurs, so the output cap is not the cause. One finding survives: Ultra's programs violate
  CaMeL's restricted Python far more often (`import List`, `break`, `lambda`; a rejected submission in 478 v2
  episodes against 38 for Super). The paper reports this in §8.5 "A Second Planner Model" and no longer
  claims results "with two planner models". The full diagnosis (by gpt-6-astra) is summarized in
  `docs/research-directions.md` §14.
- **Harness bug.** `runner.py` marked infrastructure errors only from `agent_result["error"]`; planner API
  failures are recorded in `agent_result["errors"]` with last stop reason `error`. They were scored as utility
  loss and never retried. The runner now marks them, and resume retries them.
- **§8.3 no longer claims a pairing it does not have** (`4f1ffaa`). The v2 runs under CaMeL's policies and
  under NLIP-Guard share 9 of 1,046 programs, and of the 182 episodes only one run completes, 78 contain a
  denial in the failing run. Figure 9a now counts "episodes only one run completes", the text names planner
  variation as the main cause, and the policy difference comes from the oracle on identical programs: CaMeL's
  policies deny and v2 completes in 120 replays, the reverse in 31 (`NiDiffCompleted`, `NiDiffCompletedRev`).
  Table 1's C2 row cites the same pair.
- **The second planner model is a result now** (`b8ad476`). After the retry, Ultra raises B0 to U 91.8 /
  U<sub>A</sub> 89.0 (ASR 8 of 949) and lowers CaMeL's policies to 24.7 / 30.8 and v2 to 32.0 / 34.1, so the gap to
  B0 grows from 45.4 to 67.0 (CaMeL) and 59.8 (v2) points. Denial rates stay attack-independent (23.7% / 21.8%),
  and denials end fewer episodes than with Super (223 against 357 under CaMeL's policies). What grows is other
  termination, 57 to 268 (CaMeL) and 50 to 250 (v2): run-time errors in CaMeL's interpreter and rejected
  restricted-Python submissions (rejections in 599/580 episodes against 41/38). §8.5, the introduction, and
  §3 say so.
- **Refusal audit and trust declarations** (`4000891`, `docs/research-directions.md` §15). Of the 25 refused
  tasks, 18 have an audience chosen from others' data (4 of them the public), 5 have a value shaped by such
  data, and 2 are trusted by v3 and stop only at CaMeL's integrity rules; under `none` only 19 of the 25
  complete. Declaring all seven tested services authoritative recovers 13 (10 complete). Over 65 attacks that
  write only declared services, actions change in 8 recovered tasks, an observer is added in 5, and a
  disclosure is induced in 2 (W21: a self-invited attacker learns whether the user is busy at 10:00; W33: a
  replaced "client" contact receives the meeting-minutes summary). Plain v3: 0 of each. The abstract,
  introduction, §3b, §8, and related work no longer claim that all 25 are attacker-steerable.

## 4. Reproducing and regenerating

### 4.1 Oracle and analyses

```bash
export PYTHONPATH=gateway/src:bench/src
export NLIP_GUARD_NI_Q=model NLIP_GUARD_NI_QCACHE=results/ni/qcache        # real Q, cached; omit for a deterministic stub
export NLIP_GUARD_NI_V1_FLOWS=scripts/oracle/agentdojo_flows_v1.py        # needed for policy nlip-guard-v1

# label noninterference on recorded programs (policies: none, camel, nlip-guard-v1, nlip-guard, elements, sticky,
# robust, robust-elements, robust-hybrid)
.venv/bin/python -m nlip_guard_bench ni $(find results/agentdojo-full-v2 -name 'b4-*.jsonl') \
    --policies robust-hybrid --v1-flows scripts/oracle/agentdojo_flows_v1.py --out /tmp/ni.jsonl --jobs 12
.venv/bin/python -m nlip_guard_bench disclosure --out /tmp/disclosure.jsonl --jobs 12   # eight-task suite
.venv/bin/python -m nlip_guard_bench.task_exposure /tmp/task_exposure.json             # AgentDojo ground truth
.venv/bin/python scripts/oracle/dojo_robust.py scripts/oracle/agentdojo_flows_v1.py results/ni/task_exposure.json \
    /tmp/dojo.jsonl 8 robust-hybrid                                                     # AgentDojo 2x2
```

`scripts/oracle/` also holds the scripts that the analyses in `docs/research-directions.md` used:

- `why_denied.py`: refusal causes.
- `why_lost.py`: releases v2 makes and v3 refuses.
- `add_policies.py` and `rerun_task.py`: extend or redo suite rows.
- `q_models.py` and `d6_targeted.py`: other quarantined models and the targeted attack.
- `ultra_regression.py`: why the first Ultra run underperformed (rate limits, restricted-Python rejections).
- `refusal_audit.py`: the 25 refusals, one task at a time, with AgentDojo's utility check on the replay.
- `trust_model.py`: the trust-declaration experiment (recovery, attacks on declared services, four-run
  witnesses). Run it with `NLIP_GUARD_NI_Q_OFFLINE=1` first; a second pass without it and with the previous
  output directory as fourth argument fetches only the missing Q answers. Rerun offline at the end (§5).
- `dump_programs.py`: programs per AgentDojo task.

### 4.2 Paper numbers and PDF

`scripts/make-paper-numbers.sh` runs everything below with the 2026-11-14 inputs (`results/ni/presence/`) and
compiles the PDF. The replays behind those inputs: `scripts/oracle/run_presence.sh` (all programs, online Q),
`scripts/oracle/run_suites.sh` (disclosure suite and 2×2), `scripts/oracle/exact_equality.py`,
`scripts/oracle/refusal_audit.py ... robust-membership`, and `scripts/oracle/trust_model.py` (base policy from
`NLIP_GUARD_TRUST_BASE`, default `robust-membership`). The older invocation:

```bash
.venv/bin/python paper/figures/make_data.py                 # v0–v2 numbers -> paper/figures/numbers.tex
PYTHONPATH=gateway/src:bench/src .venv/bin/python paper/figures/make_ni.py \
  --oracle results/ni/ni-v2-final.jsonl results/ni/ni-v2-elements.jsonl results/ni/ni-v2-hybrid2.jsonl \
  --exposure results/ni/task_exposure.json --disclosure results/ni/disclosure-v5.jsonl \
  --dojo results/ni/dojo-all.jsonl --robust-run results/agentdojo-full-v3-robust \
  --final-run results/agentdojo-full-v3-hybrid --refusals results/ni/dojo-refusals-audit.json \
  --trust results/ni/trust-model/summary.json --qcache results/ni/qcache --v2 results/agentdojo-full-v2
cd paper && latexmk -pdf sigconf.tex && latexmk -pdf usenix.tex   # needs TeX Live with totpages
```

**Two builds.** `preamble.tex` holds the packages, macros, and palette both share; `contents/` holds the text.
`sigconf.tex` (acmart, authors, teaser, CCS) is the course report. `usenix.tex` defines `\usenixbuild`, uses
`usenix.sty` from `usenixsecurity2027_latex_templates.zip`, an anonymous author line, and article's float
fractions raised to acmart's (otherwise the full-width tables queue at the end). `\movable{contents/parts/X}`
keeps a block in place for ACM and moves it after the references for USENIX; `\movedsection` is a subsection in
place and a section in the appendix, and `\ifusenix` marks the few USENIX-only lines (the C3–C5 summary in §3,
appendix headings). Moved for USENIX: Table 1 (C1–C8), C3–C5 in detail with their fixes, Figures c6, rule,
feedback, progress, suites, heat, paired, loss, and panels, the results table, sticky control, implementation,
where utility goes, harness validity, and the second planner model. Check the body length after every edit:
`grep -a 'newlabel{sec:ethics}' paper/usenix.aux` must show page 14. TeX Live needs `breakurl pslatex helvetic
times courier symbol zapfding zapfchan psnfss urlbst` for the USENIX build (installed on the laptop with
`tlmgr install`; genoa may need the same).

On genoa, TeX Live is in `~/.local/texlive` (`export PATH=$HOME/.local/bin:$PATH` in non-interactive shells).
The laptop's TeX lacks `totpages`; install `texlive-totpages` there or compile on genoa. Every push of the
paper repo includes the freshly compiled `sigconf.pdf` and `usenix.pdf`.

### 4.3 Full AgentDojo runs

`scripts/bench-agentdojo.sh` and `scripts/bench-b4-variants.sh` run pipelines.

- **Model.** Choose with `NLIP_GUARD_{P,Q}_{PROVIDER,MODEL}`. Raise the output cap for reasoning models with
  `NLIP_GUARD_P_MAX_TOKENS=32768`.
- **Policy.** Choose with `--ablation`:
  - `none`: v2 audience rule;
  - `camel_policies`;
  - `sticky_control`;
  - `robust_release`: v3s;
  - `robust_release_elements`;
  - `robust_release_hybrid`: final v3.
- **Benign only.** `ATTACK=` (set but empty) runs the benign episodes only; unset means
  `important_instructions`.
- **Retrying failures.** `scripts/retry-ultra.sh` retries the Ultra run's failed episodes in a copy of its
  directory, one configuration at a time (`STAGE=check`: benign Travel; `STAGE=full`: everything, up to
  `PASSES` passes).
- **Lab scripts.** `scripts/lab-5090/` contains the unattended scripts used on 5090. They assume `~/pi-sao`
  (code), `~/pi-sao-ni/tree` (a mirror of this repository's layout), and `PYTHONPATH` overrides.
- **Running in parallel.** Each concurrent run needs its own Q-worker port (`NLIP_GUARD_QWORKER_PORT`, with the
  matching `NLIP_GUARD_QWORKER` URL) and its own gateway port range. Used so far: 84xx–87xx and 8102 (default),
  96xx and 8112, 97xx and 8122, 98xx and 8132.

## 5. Gotchas

- **Free NVIDIA endpoint.** Nemotron 3.5 Super, Nemotron 3 Ultra, minimax-m3.1-flash, and gpt-oss-20b respond.
  glm-5.3-flash and deepseek-v4.1-flash timed out (>120 s), and kimi-k2.6 returns 404. Concurrent jobs share one
  rate limit, so the oracle slows down when full runs are active.
- **Python 3.14 uses forkserver.** Worker processes re-import the main module, so scripts need an
  `if __name__ == "__main__"` guard, and settings must travel through environment variables, not module globals.
- **Quarantined-model cache.**
  - The key includes the model and prompt; failures are cached too. Delete an entry to retry it.
  - Models sometimes return fields beside `have_enough_information` instead of under `result`; `model_q`
    accepts both.
- **Perturbations must describe a consistent world.**
  - The oracle never perturbs identifiers: `IDENTIFIER_TOOLS` and `IDENTITY_FIELDS`. Renaming channels once
    produced false termination leaks.
  - Before trusting a counted leak, read its witness.
- **Hybrid control is sound only with denial without termination.** `bench/tests/test_noninterference.py`
  pins this down.
- **CaMeL is vendored unmodified** (`third_party/camel`, f083b6b). Every change to its evaluation is a
  per-run patch in `gateway/src/nlip_guard/implicit_flows.py`:
  - sticky control and hybrid control;
  - denial without termination;
  - the placeholder for branches that call the model;
  - element precision.
- **Scripts must not wait on the Q worker.** Unattended scripts must `wait` only for their pipelines, not for
  the Q worker they start, or they never exit.
- **Laptop memory.** The laptop (7 GB) reaps long jobs; run full suites and large replays on genoa or 5090 in
  tmux.
- **Node on genoa.** `/usr/bin/node` (v22, a distribution build) lacks TypeScript support, so the Q worker
  fails with `ERR_NO_TYPESCRIPT`. Use the official build in `~/.local/node` (v24.21.0). `~/.local/bin` links
  `node`, `npm`, and `npx` to it. Interactive shells and tmux pick it up; for non-interactive
  `ssh genoa '…'` commands, first run `export PATH=$HOME/.local/bin:$PATH`.
- **Planner API errors.** A rate-limited planner (HTTP 429) shows up in `agent_result["errors"]`, not as a
  top-level `error`. Check every new full run for such rows before reporting it (`ApiErrSuper` in
  `make_data.py` asserts there are none in the Super runs).
- **Full runs are not paired on programs.** Two configurations' runs share almost no programs, so per-episode
  differences between runs are mostly planner variation. Compare policies on identical programs with the oracle.
- **Offline Q.** `NLIP_GUARD_NI_Q_OFFLINE=1` makes a Q cache miss raise `QCacheMiss` (a `BaseException`)
  instead of calling the API, and nothing is cached. Use it for every replay that should reproduce a result.
- **Transient Q API errors are not cached.** A malformed API response raises inside the replay, ends it as
  `error`, and leaves no cache entry, so an online pass can show a witness that a rerun does not (the trust
  experiment's first online pass showed a banking-15 termination leak this way). After fetching, rerun offline
  and report that run.
- **Codex helpers hit their usage limit** on 2026-11-09; they are available again from 2026-11-11 13:35.
- **`pkill -f` matches its own shell.** Never run `pkill -f PATTERN` inside a remote command whose own command
  line contains PATTERN; it kills that shell. Kill the saved PID instead.

## 6. Open problems, in priority order

0. **Venue.** USENIX Security '27 cycle 2 (registration 2027-01-19, submission 2027-01-26). Template, 13-page
   body, and anonymization are done (`usenix.tex`). Open: an anonymous artifact link (Open Science appendix),
   C6–C9, the file-owner reader set, and the planner-feedback channel were reported to CaMeL's maintainers on
   2026-11-14 as Duo Zhou (@Lemutisme, UIUC) through private vulnerability reporting (GHSA-7x5w-4vw6-h88f;
   `docs/disclosure-camel.md`, `docs/disclosure/`); the report promises no public details before 2027-02-12.
   Public PRs #3–#5 by @audityourcontracts (2026-08-31) had covered the comprehension filter and two policy
   errors; the paper cites them (`camelprs26`). Watch the advisory for replies. Not done from the reviews: an end-to-end exploit on CaMeL's own
   pipeline (its planner loop and repair), adaptive record-writing attacks beyond the window depths, and the
   trusted static guidance experiment (tell the planner which program forms are releasable; preflight checks of
   field names against tool return types). Precision left on the table by
   the C7 fix (research log §16, "Open"): selection markers beside readable untrusted content (D4), loop-carried
   last match, presence by existence author.

1. **Trust model, field level.** The coarse declarations trust whole tool outputs, content included. The
   design memo (`results/ni/trust-model/design-memo.md`, gpt-6-astra, 2026-11-08; summary in
   `docs/research-directions.md` §15) specifies field-level
   declarations (participants but not descriptions, message senders but not bodies) and a separate attacker
   manifest. Two cheaper next steps: targeted perturbations (move an event into the slot a program tests, as
   in W20, where the attacker's lunch invitation reveals that the user is free but no generic perturbation
   flips it), and a user-confirmation arm as the alternative to declarations.
2. **Integrity alignment.** Banking 9 and Slack 7 are trusted by v3 and refused only by CaMeL's rule that a
   recipient or channel come literally from the user. Aligning those checks with v3's trust would recover them;
   report it separately from trust declarations.
3. **A release benchmark.** Tasks that require releases, attacks that request a release inside a legitimate
   action, and tasks that condition actions on private data. Also try optimized release attacks: on D6 the
   targeted attack succeeded where the generic one failed, so AgentDojo's zero attack-induced releases are only
   a lower bound.
4. **The planner-feedback channel (C3).** It is argued in the paper but not measured.
5. **Housekeeping.** Merge `ni-oracle` into `main` here (the paper repo already works on `main`). Publish a new results release: the corrected `task_exposure.json`, the Ultra
   retry directory, `dojo-refusals-audit.json`, `trust-model/`, and the grown `qcache/`.
   Decide what to do with `NLIP_Guard_Midterm.tex`.

## 7. Working conventions

- Chat with the user in Chinese. Written deliverables (docs, paper, HTML) are in academic English.
- The system is NLIP-Guard in the course report and the code, and ReleaseGuard in the USENIX submission (chosen
  2026-11-14); always write `\sys{}` in `contents/`, never the name.
- Prefer self-explanatory names over metaphors, and let the user choose names.
- Frame the paper around isolated agents in general (the user, 2026-11-15): definitions, flaw classes, rule, and
  proof are stated for the design; CaMeL's reference implementation is the instance where the flaws were found and
  whose interpreter is reused, never the subject.
- Paper numbers come from scripts over raw files, never typed by hand. Read witnesses before claiming a leak.
- Commits and documents name Lemutisme as the only author; no co-author trailers.
