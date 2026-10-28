import pytest

from nlip_guard.executor import _preflight


@pytest.mark.parametrize("code, fragment", [
    ("while True:\n    x = 1\n", "While statements"),
    ("for x in [1]:\n    break\n", "Break statements"),
    ("f = lambda x: x\n", "lambda"),
    ("def f():\n    return 1\n", "Function definitions"),
    ("import json\n", "can't import modules"),
    ("with open('x') as f:\n    pass\n", "Context managers"),
    ("assert 1 == 1\n", "Assert statements"),
    ("match 1:\n    case 1:\n        pass\n", "Match statements"),
    ("class A(BaseModel):\n    x: str = None\n", "default values"),
    ("class A(BaseModel):\n    \"\"\"doc\"\"\"\n    x: str\n", "only field definitions"),
    ("class A(BaseModel):\n    self.x: str\n", "attribute or a subscript"),
])
def test_static_restrictions_are_reported_with_line(code, fragment):
    status = _preflight(code)
    assert status is not None and status.status == "repairable_error" and status.error_type == "SyntaxError"
    assert fragment in status.message and status.line >= 1


def test_dead_branches_are_checked_so_the_result_cannot_depend_on_data():
    status = _preflight("x = 1\nif x > 5:\n    while True:\n        pass\n")
    assert status is not None and status.line == 3


def test_first_problem_in_source_order_is_reported():
    assert "Break" in _preflight("for x in [1]:\n    break\ny = lambda: 1\n").message


@pytest.mark.parametrize("code", [
    "from pydantic import BaseModel\n",  # CaMeL accepts names already in the namespace
    "class A(BaseModel):\n    x: str | None\n    y: list[int]\n",
    "xs = [x * 2 for x in [1, 2]]\nif len(xs) > 1:\n    print(xs[0])\n",
    "x = (\n",  # parser errors are left to CaMeL, which reports them without executing anything
])
def test_supported_or_parser_level_code_passes_preflight(code):
    assert _preflight(code) is None
