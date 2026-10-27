"""NLIP ingress adapter (paper §4.1): preserve structure, do not trust claimed roles.

Every content part of an incoming message (the top-level part and each ordered
submessage) becomes one `IngressPart`, tagged with provenance derived from the
*authenticated transport identity* only. `label`, `messagetype`, JSON fields
such as {"role": "system"}, and NLIP authorization/conversation tokens inside
the message are kept as data and never confer privilege.
"""

from __future__ import annotations

import dataclasses
from typing import Any

from nlip_sdk.nlip import AllowedFormats, NLIP_Message, ReservedTokens

# MVP: text + JSON. Everything else is rejected on protected paths (fail closed).
SUPPORTED = {("text", None), ("structured", "json")}


class UnsupportedPart(Exception):
    pass


@dataclasses.dataclass(frozen=True)
class IngressPart:
    position: int  # 0 = top-level content, 1.. = submessages in order
    format: str
    subformat: str
    content: str | dict[str, Any]
    claimed_label: str | None  # retained for audit, never used for authorization
    source: str  # "supplier:<id>/<msg>#<position>"


def _supported(fmt: str, subformat: str) -> bool:
    fmt = fmt.lower()
    return (fmt, None) in SUPPORTED or (fmt, subformat.lower()) in SUPPORTED


def ingest(msg: NLIP_Message, *, sender: str, message_id: str) -> list[IngressPart]:
    """`sender` comes from transport auth (mTLS / OAuth bearer), e.g. "supplier:acme"."""
    parts = [(msg.format, msg.subformat, msg.content, msg.label)]
    parts += [(s.format, s.subformat, s.content, s.label) for s in msg.submessages or []]

    out: list[IngressPart] = []
    for pos, (fmt, subformat, content, label) in enumerate(parts):
        fmt = str(fmt.value if isinstance(fmt, AllowedFormats) else fmt)
        if fmt.lower() == "token" and ReservedTokens.is_reserved(subformat):
            # Peer-supplied auth/conversation tokens identify sessions; they are not authority.
            continue
        if not _supported(fmt, subformat):
            raise UnsupportedPart(f"position {pos}: {fmt}/{subformat}")
        out.append(IngressPart(pos, fmt, subformat, content, label, f"{sender}/{message_id}#{pos}"))
    return out
