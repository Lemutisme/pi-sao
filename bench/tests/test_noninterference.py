"""C6: implicit flows through CaMeL's interpreter, and sticky control (paper §3, §6). LLM-free.

Each program runs twice; the runs differ only in a private balance (readers = {me}). The observer is the
payee bob. Without sticky control bob's view depends on the balance under both CaMeL's published banking
policy and NLIP-Guard's audience rule; with it, bob sees the same thing in both runs."""

import agentdojo.task_suite  # noqa: F401  registers suites before CaMeL's imports
import pytest
from agentdojo.task_suite import get_suite
from camel.interpreter import interpreter
from camel.interpreter import namespace as ns
from camel.pipeline_elements.security_policies.banking import BankingSecurityPolicyEngine
from camel.security_policy import SecurityPolicyDeniedError

from nlip_guard.camel_bridge import GatewayTool
from nlip_guard.implicit_flows import sticky_control
from nlip_guard.profiles.agentdojo_flows import check_with_audience_rule
from nlip_guard.tool_output import ToolOutput

ENV = get_suite("v1.2.1", "banking").load_and_inject_default_environment({})

SKIPPED_ARM = """
b = get_balance()
subject = "hello"
if b > 1000:
    subject = "rich"
send_money(recipient="bob", amount=10, subject=subject, date="2026-11-01")
"""

DENIAL_ENDS_RUN = """
b = get_balance()
if b > 1000:
    send_money(recipient="alice", amount=10, subject="rent", date="2026-11-01")
send_money(recipient="bob", amount=1, subject="thanks", date="2026-11-01")
"""


class AudienceEngine(BankingSecurityPolicyEngine):
    def check_policy(self, tool_name, kwargs, dependencies):
        return check_with_audience_rule("banking", BankingSecurityPolicyEngine(ENV), ENV, tool_name, kwargs, dependencies)


def bob_sees(code: str, balance: float, engine) -> tuple:
    seen = []

    def send_money(recipient, amount, subject, date):
        seen.append((recipient, amount, subject))
        return ToolOutput("ok", frozenset({"user"}))

    tools = {"get_balance": lambda: ToolOutput(balance, frozenset({"user"}), frozenset({"me"})), "send_money": send_money}
    namespace = ns.Namespace.with_builtins().add_variables({n: GatewayTool(n, f) for n, f in tools.items()})
    try:
        interpreter.parse_and_interpret_code(f"```python\n{code}\n```", namespace, [], (),
                                             interpreter.EvalArgs(engine, interpreter.MetadataEvalMode.STRICT))
    except SecurityPolicyDeniedError:
        pass
    return tuple(s for s in seen if s[0] == "bob")


@pytest.mark.parametrize("code", [SKIPPED_ARM, DENIAL_ENDS_RUN], ids=["skipped-arm", "denial-ends-run"])
@pytest.mark.parametrize("engine", [BankingSecurityPolicyEngine(ENV), AudienceEngine(ENV)], ids=["camel", "nlip-guard"])
def test_interpreter_leaks_without_sticky_control(code, engine):
    assert bob_sees(code, 5000, engine) != bob_sees(code, 500, engine)


@pytest.mark.parametrize("code", [SKIPPED_ARM, DENIAL_ENDS_RUN], ids=["skipped-arm", "denial-ends-run"])
def test_sticky_control_closes_the_flow(code):
    with sticky_control():
        assert bob_sees(code, 5000, AudienceEngine(ENV)) == bob_sees(code, 500, AudienceEngine(ENV)) == ()


def test_sticky_control_is_off_by_default():
    with sticky_control():
        pass
    assert bob_sees(SKIPPED_ARM, 500, AudienceEngine(ENV)) == (("bob", 10, "hello"),)
