from __future__ import annotations

import dataclasses
from typing import Any

from .check import PUBLIC


@dataclasses.dataclass(frozen=True)
class ToolOutput:
    """A tool adapter's result plus the provenance the interpreter should attach to it."""

    value: Any
    sources: frozenset[str]  # e.g. ingress part sources for supplier data
    readers: frozenset[str] | str = PUBLIC
