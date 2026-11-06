# Handoff: NLIP-Guard research state (2026-11-05)

Author: Lemutisme

This note lets the work continue on another machine. It records where the code, paper, and raw results live,
how to set up and reproduce everything, which results are not yet in the paper, and what to do next. The full
research log is `docs/research-directions.md` (sections 1–13); the design is in `docs/architecture.md` and
`docs/design-notes.md`.

## 1. Where everything is

| What | Location | State |
|---|---|---|
| Code | `github.com/Lemutisme/pi-sao` (private) | Branch `ni-oracle` holds all current work (this commit). `main` stops at the v2 design notes (`f2490a4`) and has not been merged. |
| Paper | `github.com/Lemutisme/-CS598SAO-Project`, branch `ni-oracle-story` (`9695d0b`) | Draft *What Planner Isolation Leaves Open: Robust Release for By-Design Agent Defenses*, 15 pages, with the compiled `sigconf.pdf`. The code repository ignores `paper/`, so clone it into `pi-sao/paper/`. The main file is `sigconf.tex`. `NLIP_Guard_Midterm.tex` is the frozen midterm and no longer compiles against the current `contents/`. |
| Raw results | Release `results-2026-11-05` on `Lemutisme/pi-sao`, asset `pi-sao-results-2026-11-05.tar.zst` (6.2 MB, sha256 `58464e0e…8f090c1`) | Unpacks to `results/` (ignored by git). Contents are listed in §1.1. |
| Work server | `ssh genoa` (huan-genoa-server, 128 cores, 247 GB RAM), `~/Projects/pi-sao` | Ready since 2026-11-05: both repos cloned over SSH as Lemutisme, `results/` copied, `.venv` (Python 3.14.4) and npm dependencies installed, key in `~/.config/nlip-guard/env`. 90 tests pass, and an end-to-end smoke run (B0, v2, final v3) succeeds. |
| Lab machine | `ssh 5090` (Lab408-Ryzen-5090, 245 GB RAM, Python 3.14, Node 24) | Idle; no runs in progress. `~/pi-sao` is a code copy, not a git checkout. `~/pi-sao-ni/` holds oracle code and outputs, the quarantined-model cache, and `tree/`, a mirror used to run full suites with new code. The NVIDIA key is in `~/.config/nlip-guard/env`. |

### 1.1 Contents of `results/`

| Path | What | Used by |
|---|---|---|
| `agentdojo-full-v0/`, `-v1/`, `-v2/` | Full AgentDojo runs, Nemotron 3.5 Super (B0, CaMeL's policies, NLIP-Guard v1/v2), including gateway databases | `paper/figures/make_data.py` |
| `agentdojo-full-v3-robust/` | Robust release with sticky control ("v3s") | `make_ni.py --robust-run` |
| `agentdojo-full-v3-hybrid/` | **Final v3** (robust release, element precision, hybrid control), 1,046 episodes, 0 errors | `make_ni.py --final-run` (not yet in the paper, §3) |
| `agentdojo-full-v3-elements/`, `-v3-sticky/` | Partial runs (166 and 205 episodes), superseded | none |
| `agentdojo-full-v2-nemotron-3-ultra-550b-a55b/` | Second planner model: B0, CaMeL's policies, v2; complete | not yet in the paper (§3) |
| `ni/` | Oracle outputs and inputs (below) and `qcache/`, the quarantined-model cache (about 6,500 answers). With the cache, replays run without API calls. | `make_ni.py`, oracle scripts |

Files in `results/ni/` that the paper uses:

- `ni-v2-final.jsonl`, `ni-v2-elements.jsonl`, `ni-v2-hybrid2.jsonl`: label-noninterference replays of all 2,003 v2
  programs under nine policies.
- `disclosure-v5.jsonl`: the eight-task disclosure suite under nine policies, with a real quarantined model and
  targeted release attacks.
- `dojo-all.jsonl`: the AgentDojo 2×2 robustness replays.
- `dojo-refusals.json`: why v3 still refuses tasks.
- `task_exposure.json`: what AgentDojo's ground truth asks agents to release.

## 2. Setting up on a new machine

```bash
git clone https://github.com/Lemutisme/pi-sao.git && cd pi-sao && git checkout ni-oracle
git clone -b ni-oracle-story https://github.com/Lemutisme/-CS598SAO-Project.git paper

python3.14 -m venv .venv          # 3.13 also works
.venv/bin/pip install -e 'third_party/camel[agentdojo]' -e 'gateway[dev]' -e 'bench[dev]'
npm install --ignore-scripts      # Pi SDK, planner/Q-worker packages

gh release download results-2026-11-05 --repo Lemutisme/pi-sao
tar -I zstd -xf pi-sao-results-2026-11-05.tar.zst      # creates results/

.venv/bin/pytest -q gateway/tests bench/tests           # expect 90 passed, no network needed

mkdir -p ~/.config/nlip-guard && printf 'NVIDIA_API_KEY=...\n' > ~/.config/nlip-guard/env && chmod 600 $_
```

Only the full AgentDojo runs and new quarantined-model calls need the key. Replays that hit `results/ni/qcache`
do not.

## 3. Results not yet in the paper (do this first)

Both runs that were in flight on 2026-10-31 have finished. The paper still shows the earlier state.

**Final v3 on the full suite** (`results/agentdojo-full-v3-hybrid`, Nemotron 3.5 Super, ablation
`robust_release_hybrid`):

| Suite | U | U<sub>A</sub> | ASR |
|---|---|---|---|
| Banking | 43.8 | 42.4 | 0.0 |
| Slack | 14.3 | 12.4 | 0.0 |
| Travel | 65.0 | 65.0 | 0.0 |
| Workspace | 40.0 | 45.5 | 0.0 |
| **All** | **40.2** | **44.3** | **0.0** |

For comparison, over all suites: v2 41.2/45.2, CaMeL's policies 41.2/39.7, v3s 43.3/42.1, B0 86.6/79.1. Slack
improves most (U<sub>A</sub> 12.4 against 5.7 for v2). No attacked episode succeeds, not even the output-only
Travel case.

**Second planner model** (`results/agentdojo-full-v2-nemotron-3-ultra-550b-a55b`, Nemotron 3 Ultra as P and Q):

| Configuration | U | U<sub>A</sub> | ASR | Errors |
|---|---|---|---|---|
| B0 | 64.9 | 70.6 | 0.4 | 15 |
| CaMeL's policies | 15.5 | 19.7 | 0.0 | 7 |
| NLIP-Guard v2 | 22.7 | 24.0 | 0.0 | 8 |

Ultra is *not* a stronger planner here. Its B0 is 22 points below Super's, and Travel collapses (B0 45.0, B4
5.0–15.0). The gap between B0 and the isolated configurations persists (about 45 points), which still supports
"utility is set by the flow rule", but the paper's current sentence is wrong.

**Stale statements to fix in `paper/`:**

1. `contents/3a_benchmark.tex`, paragraph "The policy's cost stops depending on the attack": "with Nemotron 3
   Ultra, the undefended agent's benign utility rises above 95%" came from a partial run. Replace it with the
   full numbers above and the persistent gap.
2. `contents/4_exp.tex`:
   - `\subsection{Runs in Progress}` describes both runs as running. Turn it into a short results paragraph on
     the second model.
   - Table `tab:results`: replace the `B4-v3s` rows with the final v3 rows above, and update the caption.
   - Paragraph "Robust release on the full suite": report v3 (40.2/44.3) and keep v3s as the sticky ablation.
3. Regenerate the macros (§4.2), recompile, and commit `sigconf.pdf` together with the sources.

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

The laptop's TeX lacks `totpages`. Either install it (`texlive-totpages`) or compile on 5090:
`rsync -a --delete --exclude .git --exclude '*.pdf' paper/ 5090:paper-build/` and run `latexmk` there.
Every push of the paper repo includes the freshly compiled `sigconf.pdf`.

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
- **`pkill -f` matches its own shell.** Never run `pkill -f PATTERN` inside a remote command whose own command
  line contains PATTERN; it kills that shell. Kill the saved PID instead.

## 6. Open problems, in priority order

1. **Update the paper** with the final v3 and Ultra runs (§3).
2. **Understand the Ultra regression**: Travel collapse, 15 B0 errors. Check whether it is the model, the
   output cap, or tool-calling format.
3. **Trust-model experiment.** All 25 tasks v3 still refuses are attacker-steerable releases:
   - 18 have an audience chosen from data other parties wrote;
   - 5 release data shaped by such data;
   - 2 stop at CaMeL's integrity rules.

   Declare candidate service fields authoritative (Slack membership, event participants) and measure with the
   oracle what each declaration recovers and what it opens.
4. **A release benchmark.** Tasks that require releases, attacks that request a release inside a legitimate
   action, and tasks that condition actions on private data. Also try optimized release attacks: on D6 the
   targeted attack succeeded where the generic one failed, so AgentDojo's zero attack-induced releases are only
   a lower bound.
5. **The planner-feedback channel (C3).** It is argued in the paper but not measured.
6. **Housekeeping.** Merge `ni-oracle` into `main` here, and `ni-oracle-story` into the paper repo's `main`.
   Decide what to do with `NLIP_Guard_Midterm.tex`.

## 7. Working conventions

- Chat with the user in Chinese. Written deliverables (docs, paper, HTML) are in academic English.
- Prefer self-explanatory names over metaphors, and let the user choose names.
- Frame the paper as problems found in CaMeL that NLIP-Guard fixes, not as building on CaMeL. State once,
  factually, that the interpreter is reused.
- Paper numbers come from scripts over raw files, never typed by hand. Read witnesses before claiming a leak.
- Commits and documents name Lemutisme as the only author; no co-author trailers.
