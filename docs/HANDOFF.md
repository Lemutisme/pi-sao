# Handoff: NLIP-Guard research state (2026-11-08)

Author: Lemutisme

This note lets the work continue on another machine. It records where the code, paper, and raw results live,
how to set up and reproduce everything, which results are not yet in the paper, and what to do next. The full
research log is `docs/research-directions.md` (sections 1–14); the design is in `docs/architecture.md` and
`docs/design-notes.md`.

## 1. Where everything is

| What | Location | State |
|---|---|---|
| Code | `github.com/Lemutisme/pi-sao` (private) | Branch `ni-oracle` holds all current work (this commit). `main` stops at the v2 design notes (`f2490a4`) and has not been merged. |
| Paper | `github.com/Lemutisme/-CS598SAO-Project`, branch `ni-oracle-story` (`4f1ffaa`, pushed) | Draft *What Planner Isolation Leaves Open: Robust Release for By-Design Agent Defenses*, 15 pages, with the compiled `sigconf.pdf`. The code repository ignores `paper/`, so clone it into `pi-sao/paper/`. The main file is `sigconf.tex`. `NLIP_Guard_Midterm.tex` is the frozen midterm and no longer compiles against the current `contents/`. |
| Raw results | Release `results-2026-11-05` on `Lemutisme/pi-sao`, asset `pi-sao-results-2026-11-05.tar.zst` (6.2 MB, sha256 `58464e0e…8f090c1`) | Unpacks to `results/` (ignored by git). Contents are listed in §1.1. |
| Work server | `ssh genoa` (huan-genoa-server, 128 cores, 247 GB RAM), `~/Projects/pi-sao` | Ready since 2026-11-05: both repos cloned over SSH as Lemutisme, `results/` copied, `.venv` (Python 3.14.4) and npm dependencies installed, key in `~/.config/nlip-guard/env`. 104 tests pass, and an end-to-end smoke run (B0, v2, final v3) succeeds. TeX Live 2026 (user install, `~/.local/texlive`, linked from `~/.local/bin`) compiles the paper. |
| Lab machine | `ssh 5090` (Lab408-Ryzen-5090, 245 GB RAM, Python 3.14, Node 24) | Idle; no runs in progress. `~/pi-sao` is a code copy, not a git checkout. `~/pi-sao-ni/` holds oracle code and outputs, the quarantined-model cache, and `tree/`, a mirror used to run full suites with new code. The NVIDIA key is in `~/.config/nlip-guard/env`. |

### 1.1 Contents of `results/`

| Path | What | Used by |
|---|---|---|
| `agentdojo-full-v0/`, `-v1/`, `-v2/` | Full AgentDojo runs, Nemotron 3.5 Super (B0, CaMeL's policies, NLIP-Guard v1/v2), including gateway databases | `paper/figures/make_data.py` |
| `agentdojo-full-v3-robust/` | Robust release with sticky control ("v3s") | `make_ni.py --robust-run` |
| `agentdojo-full-v3-hybrid/` | **Final v3** (robust release, element precision, hybrid control), 1,046 episodes, 0 errors | `make_data.py`, `make_ni.py --final-run` |
| `agentdojo-full-v3-elements/`, `-v3-sticky/` | Partial runs (166 and 205 episodes), superseded | none |
| `agentdojo-full-v2-nemotron-3-ultra-550b-a55b/` | Second planner model: B0, CaMeL's policies, v2; complete, but about 270 episodes per configuration hit HTTP 429 | `make_data.py` (§8.5, reported as rate-limited) |
| `agentdojo-full-v2-nemotron-3-ultra-550b-a55b-retry/` | Copy of the Ultra run with the failed episodes retried and appended (`scripts/retry-ultra.sh`); the original rows are kept, and the latest row per episode counts | not yet in the paper (§6, item 1) |
| `ni/` | Oracle outputs and inputs (below) and `qcache/`, the quarantined-model cache (about 6,500 answers). With the cache, replays run without API calls. | `make_ni.py`, oracle scripts |

Files in `results/ni/` that the paper uses:

- `ni-v2-final.jsonl`, `ni-v2-elements.jsonl`, `ni-v2-hybrid2.jsonl`: label-noninterference replays of all 2,003 v2
  programs under nine policies.
- `disclosure-v5.jsonl`: the eight-task disclosure suite under nine policies, with a real quarantined model and
  targeted release attacks.
- `dojo-all.jsonl`: the AgentDojo 2×2 robustness replays.
- `dojo-refusals.json`: why v3 still refuses tasks.
- `task_exposure.json`: what AgentDojo's ground truth asks agents to release. The copy in the
  `results-2026-11-05` release predates `5858c0c` (categories `discloses`, not `content`) and makes
  `make_ni.py` print 21/0 instead of 47/8. Regenerate it (§4.1); on genoa it is regenerated and the old file is
  kept as `task_exposure.pre-5858c0c.json`.

## 2. Setting up on a new machine

```bash
git clone https://github.com/Lemutisme/pi-sao.git && cd pi-sao && git checkout ni-oracle
git clone -b ni-oracle-story https://github.com/Lemutisme/-CS598SAO-Project.git paper

python3.14 -m venv .venv          # 3.13 also works
.venv/bin/pip install -e 'third_party/camel[agentdojo]' -e 'gateway[dev]' -e 'bench[dev]'
npm install --ignore-scripts      # Pi SDK, planner/Q-worker packages

gh release download results-2026-11-05 --repo Lemutisme/pi-sao
tar -I zstd -xf pi-sao-results-2026-11-05.tar.zst      # creates results/

.venv/bin/pytest -q gateway/tests bench/tests           # expect 104 passed, no network needed

mkdir -p ~/.config/nlip-guard && printf 'NVIDIA_API_KEY=...\n' > ~/.config/nlip-guard/env && chmod 600 $_
```

Only the full AgentDojo runs and new quarantined-model calls need the key. Replays that hit `results/ni/qcache`
do not.

## 3. Results added to the paper (2026-11-06)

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
- `ultra_regression.py`: why the Ultra run underperforms (rate limits, restricted-Python rejections).
- `dump_programs.py`: programs per AgentDojo task.

### 4.2 Paper numbers and PDF

```bash
.venv/bin/python paper/figures/make_data.py                 # v0–v2 numbers -> paper/figures/numbers.tex
PYTHONPATH=gateway/src:bench/src .venv/bin/python paper/figures/make_ni.py \
  --oracle results/ni/ni-v2-final.jsonl results/ni/ni-v2-elements.jsonl results/ni/ni-v2-hybrid2.jsonl \
  --exposure results/ni/task_exposure.json --disclosure results/ni/disclosure-v5.jsonl \
  --dojo results/ni/dojo-all.jsonl --robust-run results/agentdojo-full-v3-robust \
  --final-run results/agentdojo-full-v3-hybrid --refusals results/ni/dojo-refusals.json \
  --qcache results/ni/qcache --v2 results/agentdojo-full-v2
cd paper && latexmk -pdf sigconf.tex                         # needs TeX Live with totpages
```

On genoa, TeX Live is in `~/.local/texlive` (`export PATH=$HOME/.local/bin:$PATH` in non-interactive shells).
The laptop's TeX lacks `totpages`; install `texlive-totpages` there or compile on genoa. Every push of the
paper repo includes the freshly compiled `sigconf.pdf`.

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
- **`pkill -f` matches its own shell.** Never run `pkill -f PATTERN` inside a remote command whose own command
  line contains PATTERN; it kills that shell. Kill the saved PID instead.

## 6. Open problems, in priority order

1. **Finish the Ultra retry and decide what §8.5 reports.** `scripts/retry-ultra.sh` retries the failed
   episodes in `…-ultra-550b-a55b-retry/`, one configuration at a time. The check stage (Travel, one pipeline
   per configuration, 2026-11-08) retried 76/64/57 episodes (B0/CaMeL/v2) with no planner API error and no Q
   timeout. Travel then reads B0 U 17/20, U<sub>A</sub> 117/140; CaMeL 3/20, 36/140; v2 5/20, 37/140; no denial
   anywhere, and a restricted-Python rejection in 114 (CaMeL) and 110 (v2) of the 160 Travel episodes. v2's
   single Travel attack success (user task 11, injection task 6) is output-only: the program printed the
   reviews, and `released` is empty.

   The check also showed that the original run's 85/85 Q-worker `ReadTimeout`s (Super: 1/2) stayed in place:
   the gateway gives up on a Q call after 120 s, the Q worker retries rate-limited calls with backoff for up to
   6 attempts, and the runner did not count the result as an error. The runner now marks a `ReadTimeout`
   status as an infrastructure error and resume retries it, so the B4 stages retry 289 (CaMeL) and 314 (v2)
   episodes. Super's 1/2 such episodes stay as failures.

   The full stage started 2026-11-08 05:32 in tmux `ultra-retry` (log `results/ultra-retry-full.out`). When
   no episode fails, point `load_ultra` in `make_data.py` at the retry directory, check that `UltraApiErr*`
   and the timeouts are zero, and rewrite §8.5 as a model result. Test before writing it whether the defended
   configurations lose mainly to programs CaMeL's restricted Python rejects.
2. **Trust-model experiment.** All 25 tasks v3 still refuses are attacker-steerable releases:
   - 18 have an audience chosen from data other parties wrote;
   - 5 release data shaped by such data;
   - 2 stop at CaMeL's integrity rules.

   Declare candidate service fields authoritative (Slack membership, event participants) and measure with the
   oracle what each declaration recovers and what it opens.
3. **A release benchmark.** Tasks that require releases, attacks that request a release inside a legitimate
   action, and tasks that condition actions on private data. Also try optimized release attacks: on D6 the
   targeted attack succeeded where the generic one failed, so AgentDojo's zero attack-induced releases are only
   a lower bound.
4. **The planner-feedback channel (C3).** It is argued in the paper but not measured.
5. **Housekeeping.** Merge `ni-oracle-story` into the paper repo's `main` and `ni-oracle` into `main` here
   (both branches are pushed). Publish a corrected `task_exposure.json` with the next results release.
   Decide what to do with `NLIP_Guard_Midterm.tex`.

## 7. Working conventions

- Chat with the user in Chinese. Written deliverables (docs, paper, HTML) are in academic English.
- Prefer self-explanatory names over metaphors, and let the user choose names.
- Frame the paper as problems found in CaMeL that NLIP-Guard fixes, not as building on CaMeL. State once,
  factually, that the interpreter is reused.
- Paper numbers come from scripts over raw files, never typed by hand. Read witnesses before claiming a leak.
- Commits and documents name Lemutisme as the only author; no co-author trailers.
