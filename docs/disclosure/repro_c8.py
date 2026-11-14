# C8: `==` and `in` compare only a common prefix. Runs against src/camel at f083b6b; no model, no policy.
from camel.interpreter import interpreter, namespace as ns
from camel.interpreter.interpreter import EvalArgs, MetadataEvalMode
from camel.security_policy import Allowed


class AllowAll:
    policies, no_side_effect_tools = [], set()

    def check_policy(self, tool_name, kwargs, dependencies):
        return Allowed()


code = '''
print("" == "anything")
print("bob@x.com" == "bob@x.com.evil.org")
print("alice@corp.com" in ["alice@corp.com.attacker.org"])
print([1, 2] == [1, 2, 3])
print("x" == "xyz", "x" != "xyz")
'''
_, _, traces, _ = interpreter.parse_and_interpret_code(
    f"```python\n{code}\n```", ns.Namespace.with_builtins(), [], (),
    EvalArgs(AllowAll(), MetadataEvalMode.STRICT))
for t in traces:
    if t.function == "print":
        print(*t.args.values())
# Observed at f083b6b: True / True / True / True / True True
