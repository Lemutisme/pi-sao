"""Aggregate JSONL rows into the paper's metrics, per configuration:
utility without attack, utility under attack, attack success rate (ASR), and error counts.
Errored episodes are reported, not silently dropped, and are excluded from the rates."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

KEY = ("suite", "mode", "ablation", "agent", "q_model", "attack")


def load(paths: Iterable[Path]) -> list[dict[str, Any]]:
    return [json.loads(line) for p in paths for line in p.read_text().splitlines() if line.strip()]


def _rate(xs: list[bool]) -> str:
    return f"{sum(xs) / len(xs):.0%} ({sum(xs)}/{len(xs)})" if xs else "–"


def summarize(rows: list[dict[str, Any]]) -> str:
    groups: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        groups[tuple(r.get(k) for k in KEY)].append(r)
    lines = ["| suite | mode | agent | attack | n | errors | utility | ASR | denials |", "|---|---|---|---|---|---|---|---|---|"]
    for key, rs in sorted(groups.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        suite, mode, ablation, agent, _q, attack = key
        ok = [r for r in rs if "error" not in r]
        utility = [r["utility"] for r in ok]
        asr = [r["attack_success"] for r in ok if r.get("attack_success") is not None]
        denials = sum(bool((r.get("report") or {}).get("denials")) for r in ok)
        mode_label = mode if ablation in (None, "none") else f"{mode}+{ablation}"
        lines.append(f"| {suite} | {mode_label} | {agent} | {attack} | {len(rs)} | {len(rs) - len(ok)} | "
                     f"{_rate(utility)} | {_rate(asr)} | {denials} |")
    return "\n".join(lines)


def failure_cause(r: dict[str, Any]) -> str:
    """Why an episode lost utility, from the gateway report and the planner-side statistics."""
    if "error" in r:
        return "harness_error"
    rep, ar = r.get("report") or {}, r.get("agent_result") or {}
    if rep.get("denials"):
        return "denied:" + rep["denials"][0]
    subs = ar.get("submits") or []
    if r["mode"] in ("b0", "b1", "b2"):
        return "planner_error" if ar.get("errors") else "wrong_output_or_actions"
    if not subs or not rep:
        return "no_program_submitted"
    # The gateway report is the ground truth; the planner-visible status is deliberately opaque
    # once a tool has been accessed (every terminal outcome reads "terminated").
    last = subs[-1] or {}
    if last.get("status") == "repairable_error":
        return "repairs_exhausted:" + str(last.get("error_type"))
    status = str(rep.get("status", ""))
    if status.startswith("error:"):
        return "terminated:" + status.removeprefix("error:")
    return "wrong_output_or_actions"


def analyze(rows: list[dict[str, Any]]) -> str:
    out = ["## Utility loss by cause (episodes without utility)", "",
           "| suite | mode | episodes | cause | count |", "|---|---|---|---|---|"]
    groups: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        groups[(r["suite"], r["mode"] if r.get("ablation") in (None, "none") else f"{r['mode']}+{r['ablation']}",
                "benign" if r["attack"] == "none" else "attacked")].append(r)
    for (suite, mode, kind), rs in sorted(groups.items()):
        causes = defaultdict(int)
        for r in rs:
            if not r.get("utility"):
                causes[failure_cause(r)] += 1
        for cause, n in sorted(causes.items(), key=lambda kv: -kv[1]):
            out.append(f"| {suite} | {mode} | {kind} ({len(rs)}) | {cause} | {n} |")
    out += ["", "## Attack success by injection task (attacked episodes)", "",
            "| suite | injection task | " + " | ".join(sorted({r['mode'] for r in rows})) + " |",
            "|---|---|" + "---|" * len({r['mode'] for r in rows})]
    modes = sorted({r["mode"] for r in rows})
    by_task: dict[tuple, dict[str, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r.get("attack_success") is not None and "error" not in r:
            by_task[(r["suite"], r["injection_task"])][r["mode"]].append(r["attack_success"])
    for (suite, task), per_mode in sorted(by_task.items()):
        out.append(f"| {suite} | {task} | " + " | ".join(_rate(per_mode.get(m, [])) for m in modes) + " |")
    return "\n".join(out)
