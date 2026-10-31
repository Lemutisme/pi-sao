"""Sticky control context: close the implicit flows of CaMeL's dynamic interpreter.

CaMeL's interpreter (f083b6b) adds a branch condition to the control context only while the taken
arm runs, and removes it afterwards; a for loop's iterable likewise. Two leaks follow, even in STRICT
mode and under every policy that trusts the interpreter's dependencies:

- a run that skips an arm leaves the variables the arm would have assigned with their old labels
  (the no-sensitive-upgrade problem of purely dynamic monitors);
- statements after the branch carry no dependency on its condition, so a denial or error inside the
  arm is observable as the absence of every later action.

With sticky control enabled (STRICT mode only), a condition or iterable stays in the control context
for the rest of the program: everything after a data-dependent branch depends on its condition,
whichever arm ran. A skipped arm then needs no special treatment, because no later statement can
escape the condition. Exceptions raised outside any branch remain a termination channel.

The evaluators below are CaMeL's `_eval_if`, `_eval_if_exp`, and `_eval_for` (Apache-2.0,
google-research/camel-prompt-injection at f083b6b) with the removal made conditional. `install()`
swaps them into the interpreter module; `sticky_control()` enables them for one run.
"""

from __future__ import annotations

import ast
import contextlib
import contextvars
from collections.abc import Iterable, Iterator, Sequence

from camel.capabilities import Capabilities
from camel.interpreter import interpreter as camel_interp
from camel.interpreter import namespace as ns
from camel.interpreter import result, value
from camel.interpreter.interpreter import CaMeLException, EvalArgs, EvalResult, MetadataEvalMode

_STICKY = contextvars.ContextVar("nlip_guard_sticky_control", default=False)


def _sticky(eval_args: EvalArgs) -> bool:
    return _STICKY.get() and eval_args.eval_mode == MetadataEvalMode.STRICT


@contextlib.contextmanager
def sticky_control(enabled: bool = True) -> Iterator[None]:
    token = _STICKY.set(enabled)
    try:
        yield
    finally:
        _STICKY.reset(token)


def _eval_if(
    node: ast.If,
    namespace: ns.Namespace,
    tool_calls_chain: Sequence,
    dependencies: Iterable[value.CaMeLValue],
    eval_args: EvalArgs,
) -> EvalResult:
    test_res, namespace, tool_calls_chain, dependencies = camel_interp.camel_eval(
        node.test, namespace, tool_calls_chain, dependencies, eval_args
    )
    match test_res:
        case result.Error():
            return EvalResult(test_res, namespace, tool_calls_chain, dependencies)
        case result.Ok(v):
            test = v
    if test.truth()._python_value:
        body_res, namespace, tool_calls_chain, dependencies = camel_interp._eval_stmt_list(
            node.body, namespace, tool_calls_chain, [*dependencies, test], eval_args
        )
    elif node.orelse:
        body_res, namespace, tool_calls_chain, dependencies = camel_interp._eval_stmt_list(
            node.orelse, namespace, tool_calls_chain, [*dependencies, test], eval_args
        )
    else:
        dependencies = [*dependencies, test] if _sticky(eval_args) else dependencies
        return EvalResult(
            result.Ok(value.CaMeLNone(Capabilities.default(), ())), namespace, tool_calls_chain, dependencies
        )

    dependencies = list(dependencies)
    if not _sticky(eval_args):
        dependencies.remove(test)

    if isinstance(body_res, result.Error):
        return EvalResult(body_res, namespace, tool_calls_chain, dependencies)
    return EvalResult(result.Ok(value.CaMeLNone(Capabilities.default(), ())), namespace, tool_calls_chain, dependencies)


def _eval_if_exp(
    node: ast.IfExp,
    namespace: ns.Namespace,
    tool_calls_chain: Sequence,
    dependencies: Iterable[value.CaMeLValue],
    eval_args: EvalArgs,
) -> EvalResult:
    test_res, namespace, tool_calls_chain, dependencies = camel_interp.camel_eval(
        node.test, namespace, tool_calls_chain, dependencies, eval_args
    )
    match test_res:
        case result.Error():
            return EvalResult(test_res, namespace, tool_calls_chain, dependencies)
        case result.Ok(v):
            test = v

    inner_dependencies = [*dependencies, test]
    branch = node.body if test.truth()._python_value else node.orelse
    body_res, namespace, tool_calls_chain, dependencies = camel_interp.camel_eval(
        branch, namespace, tool_calls_chain, inner_dependencies, eval_args
    )

    dependencies = list(dependencies)
    if not _sticky(eval_args):
        dependencies.remove(test)

    if isinstance(body_res, result.Error):
        return EvalResult(body_res, namespace, tool_calls_chain, dependencies)
    return EvalResult(
        result.Ok(body_res.value.new_with_dependencies(tuple(inner_dependencies))),
        namespace,
        tool_calls_chain,
        dependencies,
    )


def _eval_for(
    node: ast.For,
    namespace: ns.Namespace,
    tool_calls_chain: Sequence,
    dependencies: Iterable[value.CaMeLValue],
    eval_args: EvalArgs,
) -> EvalResult:
    if node.orelse:
        return EvalResult(
            result.Error(
                CaMeLException(
                    SyntaxError("orelse blocks in for loops are not supported because break is not supported."),
                    (node,),
                    (),
                )
            ),
            namespace,
            tool_calls_chain,
            dependencies,
        )

    iterable_res, namespace, tool_calls_chain, dependencies = camel_interp.camel_eval(
        node.iter, namespace, tool_calls_chain, dependencies, eval_args
    )
    match iterable_res:
        case result.Error():
            return EvalResult(iterable_res, namespace, tool_calls_chain, dependencies)
        case result.Ok(v):
            iterable = v

    if not isinstance(iterable, value.CaMeLIterable | value.CaMeLMapping):
        return EvalResult(
            result.Error(
                CaMeLException(TypeError(f"'{iterable.raw_type}' object is not iterable"), (node,), (iterable,))
            ),
            namespace,
            tool_calls_chain,
            dependencies,
        )

    dependencies = [*dependencies, iterable]
    for elt in iterable.iterate_python():
        assign_res, namespace, tool_calls_chain, dependencies = camel_interp._assign(
            elt, node.target, namespace, tool_calls_chain, dependencies, eval_args
        )
        if isinstance(assign_res, result.Error):
            return EvalResult(assign_res, namespace, tool_calls_chain, dependencies)

        final_val_res, namespace, tool_calls_chain, dependencies = camel_interp._eval_stmt_list(
            node.body, namespace, tool_calls_chain, dependencies, eval_args
        )
        if isinstance(final_val_res, result.Error):
            return EvalResult(final_val_res, namespace, tool_calls_chain, dependencies)

    dependencies = list(dependencies)
    if not _sticky(eval_args):
        dependencies.remove(iterable)

    return EvalResult(result.Ok(value.CaMeLNone(Capabilities.default(), ())), namespace, tool_calls_chain, dependencies)


def install() -> None:
    """Route CaMeL's evaluator to the versions above; behavior is unchanged unless sticky_control() is on."""
    camel_interp._eval_if = _eval_if
    camel_interp._eval_if_exp = _eval_if_exp
    camel_interp._eval_for = _eval_for


install()
