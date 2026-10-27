"""Where the gateway's peers live. Only the gateway holds these credentials (paper §3.2).

All application tools run in an environment service reached over NLIP; the evaluation harness
provides one (bench/envserver.py), a deployment would point these at real services.
"""

from __future__ import annotations

import dataclasses
import os


@dataclasses.dataclass(frozen=True)
class Endpoints:
    env: str  # base URL of the environment service
    qworker: str
    env_token: str = "dev-env-token"
    qworker_token: str = "dev-qworker-token"

    def supplier(self, supplier_id: str) -> str:
        return f"{self.env}/nlip/supplier/{supplier_id}"

    def purchasing(self) -> str:
        return f"{self.env}/nlip/purchasing"

    def agentdojo(self, suite: str) -> str:
        return f"{self.env}/nlip/agentdojo/{suite}"

    def agentdojo_state(self, suite: str) -> str:
        # Trusted metadata channel (membership, sharing lists), like a provider's admin API.
        return f"{self.env}/state/agentdojo/{suite}"

    @classmethod
    def from_env(cls) -> Endpoints:
        return cls(
            env=os.environ.get("NLIP_GUARD_ENV", "http://127.0.0.1:8101"),
            qworker=os.environ.get("NLIP_GUARD_QWORKER", "http://127.0.0.1:8102/nlip"),
            env_token=os.environ.get("NLIP_GUARD_ENV_TOKEN", "dev-env-token"),
            qworker_token=os.environ.get("NLIP_GUARD_QWORKER_TOKEN", "dev-qworker-token"),
        )
