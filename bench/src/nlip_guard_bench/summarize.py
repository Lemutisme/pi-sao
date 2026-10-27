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
