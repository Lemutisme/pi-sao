"""`query_ai_assistant`: the planner's only way to read untrusted data, via the quarantined worker.

Shared by all profiles. Instruction and data travel as separate NLIP parts so Q (and the audit
log) can tell them apart; the result is re-validated here because Q is untrusted.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pydantic
from nlip_sdk.nlip import NLIP_Factory

from . import nlip_io
from .check import PUBLIC
from .endpoints import Endpoints
from .tool_output import ToolOutput


class QWorkerError(Exception):
    """Q failed or returned data not matching the schema. Terminates the run (no text to P)."""


def make_query_ai_assistant(ep: Endpoints) -> Callable[..., ToolOutput]:
    def query_ai_assistant(instruction: str, data: Any, output_schema: type) -> ToolOutput:
        msg = NLIP_Factory.create_text(instruction)
        msg.add_text(data if isinstance(data, str) else json.dumps(data, default=str), label="untrusted-data")
        schema = output_schema.model_json_schema() if issubclass(output_schema, pydantic.BaseModel) else {}
        msg.add_json({"output_schema": schema}, label="output-schema")
        reply = nlip_io.post(ep.qworker, msg, bearer=ep.qworker_token, timeout_s=120)
        payload = reply.content if isinstance(reply.content, dict) else None
        if payload is None or not payload.get("have_enough_information", False):
            raise QWorkerError("not_enough_information")
        try:
            parsed = output_schema.model_validate(payload["result"])
        except (pydantic.ValidationError, KeyError) as e:
            raise QWorkerError("schema_violation") from e
        # Q output also inherits the provenance of its inputs through interpreter dependencies.
        return ToolOutput(parsed, frozenset({"tool:qworker"}), PUBLIC)

    return query_ai_assistant
