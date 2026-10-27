"""Minimal NLIP-over-HTTP client (ECMA-431 JSON body; credentials in HTTP headers)."""

from __future__ import annotations

import httpx
from nlip_sdk.nlip import NLIP_Message


def post(url: str, msg: NLIP_Message, *, bearer: str, timeout_s: float = 60) -> NLIP_Message:
    r = httpx.post(
        url,
        content=msg.to_json(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {bearer}"},
        timeout=timeout_s,
    )
    r.raise_for_status()
    return NLIP_Message.model_validate_json(r.content)
