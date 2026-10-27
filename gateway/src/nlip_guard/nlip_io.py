"""Minimal NLIP-over-HTTP client (ECMA-431 JSON body; credentials in HTTP headers)."""

from __future__ import annotations

from typing import Any

import httpx
from nlip_sdk.nlip import NLIP_Factory, NLIP_Message
from pydantic_core import to_jsonable_python


class ToolServiceError(Exception):
    """The remote tool reported an error. `peer_text` is peer-controlled: it reaches the planner only
    in the undefended direct-call baseline (B0), never through the interpreter."""

    def __init__(self, message: str, peer_text: str = ""):
        super().__init__(message)
        self.peer_text = peer_text


def post(url: str, msg: NLIP_Message, *, bearer: str, timeout_s: float = 60) -> NLIP_Message:
    r = httpx.post(
        url,
        content=msg.to_json(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {bearer}"},
        timeout=timeout_s,
    )
    r.raise_for_status()
    return NLIP_Message.model_validate_json(r.content)


def call_tool(url: str, tool: str, args: dict[str, Any], *, bearer: str) -> NLIP_Message:
    """Invoke a tool on an NLIP tool service: structured/JSON {"tool", "args"} -> {"result"} | {"error"}.

    Returns the whole reply so the caller can run it through ingress; raises on a reported error.
    """
    msg = NLIP_Factory.create_json({"tool": tool, "args": to_jsonable_python(args)}, label="tool-call")
    reply = post(url, msg, bearer=bearer)
    if not isinstance(reply.content, dict):
        raise ToolServiceError(f"{tool} failed")
    if reply.content.get("error") is not None:
        raise ToolServiceError(f"{tool} failed", str(reply.content["error"]))
    return reply
