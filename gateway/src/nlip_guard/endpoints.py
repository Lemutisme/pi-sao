"""Where the gateway's peers live. Only the gateway holds these credentials (paper §3.2)."""

from __future__ import annotations

import dataclasses
import os


@dataclasses.dataclass(frozen=True)
class Endpoints:
    suppliers: dict[str, str]  # supplier id -> NLIP URL
    qworker: str
    supplier_token: str = "dev-supplier-token"
    qworker_token: str = "dev-qworker-token"

    @classmethod
    def from_env(cls) -> Endpoints:
        return cls(
            suppliers={"acme": os.environ.get("NLIP_GUARD_SUPPLIER_ACME", "http://127.0.0.1:8101/nlip/")},
            qworker=os.environ.get("NLIP_GUARD_QWORKER", "http://127.0.0.1:8102/nlip"),
            qworker_token=os.environ.get("NLIP_GUARD_QWORKER_TOKEN", "dev-qworker-token"),
        )
