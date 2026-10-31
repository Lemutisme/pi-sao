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

from camel.capabilities import Capabilities, sources
from camel.interpreter import interpreter as camel_interp
from camel.interpreter import namespace as ns
from camel.interpreter import result, value
from camel.interpreter.interpreter import CaMeLException, EvalArgs, EvalResult, MetadataEvalMode
from camel.security_policy import Denied, SecurityPolicyDeniedError

_STICKY = contextvars.ContextVar("nlip_guard_sticky_control", default=False)


def _sticky(eval_args: EvalArgs) -> bool:
    return _STICKY.get() and eval_args.eval_mode == MetadataEvalMode.STRICT


# Hybrid control (Russo and Sabelfeld, CSF 2010), a more precise alternative to sticky control once denials no
# longer end the run. After a branch, only the variables that either arm may assign (found statically) are
# upgraded with the condition, in every run; later statements do not otherwise depend on it. After a loop, the
# variables its body may assign are upgraded with the iteration (zero iterations assign nothing). Exceptions other
# than denials still end the run, so the guarantee stays termination-insensitive.
_HYBRID = contextvars.ContextVar("nlip_guard_hybrid_control", default=False)


@contextlib.contextmanager
def hybrid_control(enabled: bool = True) -> Iterator[None]:
    token = _HYBRID.set(enabled)
    try:
        yield
    finally:
        _HYBRID.reset(token)


def _hybrid(eval_args: EvalArgs) -> bool:
    return _HYBRID.get() and eval_args.eval_mode == MetadataEvalMode.STRICT


def _assigned(stmts: list[ast.stmt]) -> set[str]:
    """Variables a statement list may assign, including objects whose attributes or items it sets."""
    names: set[str] = set()
    for stmt in stmts:
        for n in ast.walk(stmt):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                names.add(n.id)
            elif isinstance(n, ast.Attribute | ast.Subscript) and isinstance(n.ctx, ast.Store):
                base = n.value
                while isinstance(base, ast.Attribute | ast.Subscript):
                    base = base.value
                if isinstance(base, ast.Name):
                    names.add(base.id)
    return names


def _upgrade(namespace: ns.Namespace, names: set[str], by: value.CaMeLValue) -> None:
    for name in names:
        current = namespace.get(name)
        if current is not None and not current.is_builtin:
            namespace.set_variable(name, current.new_with_dependencies((by,)))


# In STRICT mode a call to the quarantined model makes every later statement depend on that call's inputs.
# Inside an arm, that dependency exists only in runs that took the arm, so the label of every later action
# would itself reveal the branch. A static look at both arms (a hybrid monitor) closes this: if either arm
# calls the quarantined model, every run continues with a placeholder dependency that is private and untrusted,
# standing for the inputs the arm may have read.
_ARM_MAY_READ = value.CaMeLNone(
    Capabilities(frozenset({sources.Tool("branch_may_query_model", frozenset())}), frozenset()), ())


def _calls_model(stmts: list[ast.stmt]) -> bool:
    return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "query_ai_assistant"
               for s in stmts for n in ast.walk(s))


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
        if _sticky(eval_args):
            dependencies = [*dependencies, test, *([_ARM_MAY_READ] if _calls_model(node.body) else [])]
        elif _hybrid(eval_args):
            _upgrade(namespace, _assigned(node.body), test)
            dependencies = [*dependencies, *([_ARM_MAY_READ] if _calls_model(node.body) else [])]
        return EvalResult(
            result.Ok(value.CaMeLNone(Capabilities.default(), ())), namespace, tool_calls_chain, dependencies
        )

    dependencies = list(dependencies)
    if not _sticky(eval_args):
        dependencies.remove(test)
    if (_sticky(eval_args) or _hybrid(eval_args)) and _calls_model(node.body + node.orelse):
        dependencies.append(_ARM_MAY_READ)
    if _hybrid(eval_args):
        _upgrade(namespace, _assigned(node.body + node.orelse), test)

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

    iteration = _structure(iterable) if _ELEMENTS.get() else iterable
    dependencies = [*dependencies, iteration]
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
        dependencies.remove(iteration)
    if (_sticky(eval_args) or _hybrid(eval_args)) and _calls_model(node.body):
        dependencies.append(_ARM_MAY_READ)  # zero iterations read nothing; the label must not reveal that
    if _hybrid(eval_args):
        _upgrade(namespace, _assigned([*node.body, ast.Assign(targets=[node.target], value=node.iter)]), iteration)

    return EvalResult(result.Ok(value.CaMeLNone(Capabilities.default(), ())), namespace, tool_calls_chain, dependencies)


# Denial without termination. A denial that ends the run tells every later observer that it happened, so an
# action released after it (correctly, under robust release) still reveals the condition that led to the
# denied call. With continue_on_denial(), a denied call is skipped instead: it evaluates to None, labeled with
# the call's arguments and control context, and the program continues, so later actions occur whether or
# not the earlier call was allowed. Exceptions other than denials still end the run.
_CONTINUE = contextvars.ContextVar("nlip_guard_continue_on_denial", default=False)
_LAST_DENIAL: contextvars.ContextVar[tuple | None] = contextvars.ContextVar("nlip_guard_last_denial", default=None)


@contextlib.contextmanager
def continue_on_denial(enabled: bool = True) -> Iterator[None]:
    token = _CONTINUE.set(enabled)
    try:
        yield
    finally:
        _CONTINUE.reset(token)


class DenialRecorder:
    """Wraps a CaMeL SecurityPolicyEngine and remembers what each denied call depended on."""

    def __init__(self, inner):
        self.inner = inner
        self.policies = getattr(inner, "policies", [])
        self.no_side_effect_tools = getattr(inner, "no_side_effect_tools", set())

    def check_policy(self, tool_name, kwargs, dependencies):
        res = self.inner.check_policy(tool_name, kwargs, dependencies)
        if isinstance(res, Denied):
            _LAST_DENIAL.set((*kwargs.values(), *dependencies))
        return res


_camel_eval_call = camel_interp._eval_call


def _eval_call(node, namespace, tool_calls_chain, dependencies, eval_args) -> EvalResult:
    try:
        return _camel_eval_call(node, namespace, tool_calls_chain, dependencies, eval_args)
    except SecurityPolicyDeniedError:
        inputs = _LAST_DENIAL.get()
        if not _CONTINUE.get() or inputs is None:
            raise
        _LAST_DENIAL.set(None)
        skipped = value.CaMeLNone(Capabilities.camel(), tuple(inputs))
        return EvalResult(result.Ok(skipped), namespace, tool_calls_chain, dependencies)


# Element precision. CaMeL makes `seq[i]`, `d[k]`, `len(seq)` and every statement in a `for` loop depend on the
# whole container, so the result of indexing a list depends on every element in it. Following structure labels
# for objects and arrays in dynamic IFC (Hedin and Sabelfeld, CSF 2012), a container's *structure* (its length,
# its order, its keys) is labeled by the container's own capabilities and by the dependencies of the operation
# that produced it, and each element by its own. Sound because CaMeL containers are immutable to programs
# (`append` is not exposed): every operation that changes structure builds a new container whose own
# dependencies include its inputs, and comprehensions, `sorted`, `max`, membership tests, and `str` keep
# depending on whole containers.
_ELEMENTS = contextvars.ContextVar("nlip_guard_element_precision", default=False)


@contextlib.contextmanager
def element_precision(enabled: bool = True) -> Iterator[None]:
    token = _ELEMENTS.set(enabled)
    try:
        yield
    finally:
        _ELEMENTS.reset(token)


class StructureOf(value.CaMeLNone):
    """Stands for a container's structure: its own capabilities and the dependencies that produced it."""


def _structure(container: value.CaMeLValue) -> value.CaMeLValue:
    keys = tuple(container._python_value.keys()) if isinstance(container, value.CaMeLMapping) else ()
    return StructureOf(container.metadata, (*container._dependencies, *keys))


_camel_index = value.CaMeLSequence.index
_camel_len = value.CaMeLSequence.len
_camel_get = value.CaMeLMapping.get


def _index(self, index):
    if not _ELEMENTS.get():
        return _camel_index(self, index)
    return self._python_value[index.raw].new_with_dependencies((_structure(self), index))


def _len(self):
    if not _ELEMENTS.get():
        return _camel_len(self)
    return value.CaMeLInt(len(self._python_value), Capabilities.camel(), (_structure(self),))


def _get(self, key):
    if not _ELEMENTS.get():
        return _camel_get(self, key)
    dict_key = next((el for el in self.iterate_python() if el.eq(key)), None)
    if dict_key is None:
        raise KeyError(key)
    return self._python_value[dict_key].new_with_dependencies((_structure(self), key))


def install() -> None:
    """Route CaMeL's evaluator to the versions above; behavior is unchanged unless enabled per run."""
    camel_interp._eval_if = _eval_if
    camel_interp._eval_if_exp = _eval_if_exp
    camel_interp._eval_for = _eval_for
    camel_interp._eval_call = _eval_call
    value.CaMeLSequence.index = _index
    value.CaMeLSequence.len = _len
    value.CaMeLMapping.get = _get


install()
