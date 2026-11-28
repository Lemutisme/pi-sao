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
import dataclasses
from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import Any

from camel.capabilities import Capabilities, get_all_readers, readers, sources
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
        elif current is None and _SKIP_ALL.get():
            # An arm not taken would have bound it: reading it would fail in this run only, by the condition
            # (P9). Bind it to a skipped value that carries the condition, as the arm's skip would.
            namespace.set_variable(name, Skipped(Capabilities.camel(), (by,)))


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


# Release placement (2026-11-22). Hybrid control rejoins after a branch, so the same release made in one arm, or
# in a later branch on the same condition, can sit before or after a release that only the attacker's records
# cause (a reply to its own email), and the order an observer sees reveals the condition. Robust release
# declassifies only under trusted control, but trust is flow-sensitive and can differ between two worlds an observer
# cannot tell apart, so the rule keeps every non-public condition. With release_placement(), if either arm of a branch on such a condition, or the body of a loop over
# such an iteration, may make a state-changing call (found statically), every later step keeps the condition in
# its control context, as under sticky control; a later release the attacker's records cause then needs a
# declassification, which an iteration over an open collection never gets.
_PLACEMENT: contextvars.ContextVar[tuple[frozenset[str], Any] | None] = contextvars.ContextVar(
    "nlip_guard_release_placement", default=None)


@contextlib.contextmanager
def release_placement(acting: frozenset[str] | None, places: Any = None) -> Iterator[None]:
    """`acting`: the tools that change state; `places(v)`: whether condition v keeps its place (not public). None
    disables the rule."""
    token = _PLACEMENT.set(None if acting is None else (acting, places))
    try:
        yield
    finally:
        _PLACEMENT.reset(token)


def _may_act(stmts: list[ast.stmt]) -> bool:
    """Whether the statements may make a state-changing call (found statically; needs release placement)."""
    rule = _PLACEMENT.get()
    return rule is not None and any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in rule[0]
                                    for st in stmts for n in ast.walk(st))


def _keeps(test: value.CaMeLValue, stmts: list[ast.stmt], eval_args: EvalArgs) -> bool:
    """Under hybrid control with release placement: the condition stays in the context after the statement."""
    rule = _PLACEMENT.get()
    if rule is None or not _hybrid(eval_args):
        return False
    return _may_act(stmts) and (rule[1] is None or rule[1](test))


# Uniform loops (2026-11-26, counterexample 5). Release placement threads the kept context from one iteration of a
# loop to the next, so an iteration over a record the observer may not read, whose body may act, makes every later
# iteration private to that observer. Whether an iteration over the observer's own record (a reply to the
# attacker's email) is observable then depends on whether a record the observer may not read comes before it. The
# principle: whatever may change the kept context runs under a context that is decided before it starts. With
# uniform_loops(), every iteration of a loop over a view whose body may act depends on the membership of what it
# iterates (the whole list, or the part that a selection by identity names), not only on its own record.
_UNIFORM = contextvars.ContextVar("nlip_guard_uniform_loops", default=False)


@contextlib.contextmanager
def uniform_loops(enabled: bool = True) -> Iterator[None]:
    token = _UNIFORM.set(enabled)
    try:
        yield
    finally:
        _UNIFORM.reset(token)


# A comprehension whose elements or filters may act is the loop it abbreviates (2026-11-28): the 11-27 build applied
# uniform loops to `for` statements only. A separate switch keeps the earlier policies' replays reproducible.
_UNIFORM_COMPREHENSIONS = contextvars.ContextVar("nlip_guard_uniform_comprehensions", default=False)


@contextlib.contextmanager
def uniform_comprehensions(enabled: bool = True) -> Iterator[None]:
    token = _UNIFORM_COMPREHENSIONS.set(enabled)
    try:
        yield
    finally:
        _UNIFORM_COMPREHENSIONS.reset(token)


@contextlib.contextmanager
def sticky_control(enabled: bool = True) -> Iterator[None]:
    token = _STICKY.set(enabled)
    try:
        yield
    finally:
        _STICKY.reset(token)


def _eval_test(test, namespace, tool_calls_chain, dependencies, eval_args) -> EvalResult:
    """A branch condition. A test of whether a tool's list is empty is labeled with what its answer depends on
    (_emptiness_test); every other condition is evaluated as usual."""
    if _MEMBERSHIP.get() and eval_args.eval_mode == MetadataEvalMode.STRICT:
        answer = _emptiness_test(test, namespace)
        if answer is not None:
            return EvalResult(result.Ok(answer), namespace, tool_calls_chain, dependencies)
    return camel_interp.camel_eval(test, namespace, tool_calls_chain, dependencies, eval_args)


def _eval_if(
    node: ast.If,
    namespace: ns.Namespace,
    tool_calls_chain: Sequence,
    dependencies: Iterable[value.CaMeLValue],
    eval_args: EvalArgs,
) -> EvalResult:
    test_res, namespace, tool_calls_chain, dependencies = _eval_test(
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
            dependencies = [*dependencies, *([_ARM_MAY_READ] if _calls_model(node.body) else []),
                            *([test] if _keeps(test, node.body, eval_args) else [])]
        return EvalResult(
            result.Ok(value.CaMeLNone(Capabilities.default(), ())), namespace, tool_calls_chain, dependencies
        )

    dependencies = list(dependencies)
    if not _sticky(eval_args) and not _keeps(test, node.body + node.orelse, eval_args):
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
    test_res, namespace, tool_calls_chain, dependencies = _eval_test(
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
    if not _sticky(eval_args) and not _keeps(test, [node.body, node.orelse], eval_args):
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
    presence = _presence_of(iterable) if _hybrid(eval_args) else None
    if presence is not None:
        return _eval_for_over_view(node, iterable, iteration, presence, namespace, tool_calls_chain, dependencies,
                                   eval_args)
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
    if not _sticky(eval_args) and not _keeps(iteration, node.body, eval_args):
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
_SKIP_ERRORS = contextvars.ContextVar("nlip_guard_skip_errors_of_skipped_calls", default=True)
_LAST_DENIAL: contextvars.ContextVar[tuple | None] = contextvars.ContextVar("nlip_guard_last_denial", default=None)


@contextlib.contextmanager
def continue_on_denial(enabled: bool = True, skip_errors: bool = True) -> Iterator[None]:
    """`skip_errors=False` restores the first build, in which an error caused by a skipped call ended the run."""
    token, errors = _CONTINUE.set(enabled), _SKIP_ERRORS.set(skip_errors)
    try:
        yield
    finally:
        _CONTINUE.reset(token)
        _SKIP_ERRORS.reset(errors)


# Labeled writes (2026-11-26, counterexample 6). A released action changes the world the rest of the run reads: an
# email joins the sent folder, an event the calendar. The service then attests the user as the record's author, but
# the agent wrote it, possibly from untrusted or private data, so reading it back as the user's own statement would
# let the attacker's content become trusted (and a private value readable). With labeled_writes(), every released
# state-changing call is remembered with what it depended on (its arguments and its control context), and the
# value of every later tool call depends on all of them: a sound over-approximation of labeling each written record
# and the collections it joined.
class WrittenBy(value.CaMeLNone):
    """Stands for the run's own writes: what a released state-changing call depended on."""


_WRITES: contextvars.ContextVar[tuple[frozenset[str], list, Any] | None] = contextvars.ContextVar(
    "nlip_guard_labeled_writes", default=None)


@contextlib.contextmanager
def labeled_writes(tools: Iterable[str] | None, trusted: Any = None) -> Iterator[None]:
    """`tools`: the suite's tools, whose results then depend on the run's earlier writes. None disables the rule.
    Which calls write is release placement's set of state-changing tools. `trusted(v)`, if given, lets a write be
    summarized when it is made (its readers and whether it is trusted), so that later checks need not walk what it
    depended on; the label is the same."""
    token = _WRITES.set(None if tools is None else (frozenset(tools) - {"query_ai_assistant"}, [], trusted))
    try:
        yield
    finally:
        _WRITES.reset(token)


def _note_write(tool_name: str, depended_on: tuple) -> None:
    writes, rule = _WRITES.get(), _PLACEMENT.get()
    if writes is None or rule is None or tool_name not in rule[0]:
        return
    trusted = writes[2]
    if trusted is None:
        writes[1].append(WrittenBy(Capabilities.camel(), depended_on))
        return
    deps = [v for v in depended_on if isinstance(v, value.CaMeLValue)]
    who: Any = readers.Public()
    for v in deps:
        who &= get_all_readers(v)[0]
    author = frozenset({sources.SourceEnum.User}) if all(trusted(v) for v in deps) else frozenset()
    writes[1].append(WrittenBy(Capabilities(frozenset({sources.Tool("written_by_this_run", author)}), who), ()))


def _with_writes(node: ast.Call, res: EvalResult) -> EvalResult:
    writes = _WRITES.get()
    if (writes is None or not writes[1] or not isinstance(node.func, ast.Name) or node.func.id not in writes[0]
            or not isinstance(res.result, result.Ok)):
        return res
    return EvalResult(result.Ok(res.result.value.new_with_dependencies(tuple(writes[1]))), res.namespace,
                      res.tool_calls_chain, res.dependencies)


class DenialRecorder:
    """Wraps a CaMeL SecurityPolicyEngine and remembers what each denied call depended on (and, with labeled
    writes, what each released state-changing call depended on)."""

    def __init__(self, inner):
        self.inner = inner
        self.policies = getattr(inner, "policies", [])
        self.no_side_effect_tools = getattr(inner, "no_side_effect_tools", set())

    def check_policy(self, tool_name, kwargs, dependencies):
        dependencies = tuple(dependencies)
        res = self.inner.check_policy(tool_name, kwargs, dependencies)
        if isinstance(res, Denied):
            _LAST_DENIAL.set((*kwargs.values(), *dependencies))
        else:
            _note_write(tool_name, (*kwargs.values(), *dependencies))
        return res


_camel_eval_call = camel_interp._eval_call


class Skipped(value.CaMeLNone):
    """The value of a call that the policy denied and the run skipped."""


# Attempt placement (2026-11-22). Trust is flow-sensitive, so a trusted private condition can decide whether a
# value is trusted, and so whether a later declassification is released or skipped; whether it happened, and where,
# then depends on the condition, and a release the attacker's records cause orders it. With attempt_placement(),
# every call whose audience may not read some of its inputs (a declassification attempt, released or skipped)
# makes every later step depend on those inputs.
_ATTEMPTS = contextvars.ContextVar("nlip_guard_attempt_placement", default=False)
_LAST_ATTEMPT: contextvars.ContextVar[tuple | None] = contextvars.ContextVar("nlip_guard_last_attempt", default=None)


@contextlib.contextmanager
def attempt_placement(enabled: bool = True) -> Iterator[None]:
    token = _ATTEMPTS.set(enabled)
    try:
        yield
    finally:
        _ATTEMPTS.reset(token)


def note_attempt(hidden: Iterable[value.CaMeLValue]) -> None:
    """Called by a policy for a call that would declassify `hidden` (whatever it then decides)."""
    if _ATTEMPTS.get():
        _LAST_ATTEMPT.set(tuple(hidden))


def _with_attempt(res: EvalResult) -> EvalResult:
    attempt = _LAST_ATTEMPT.get()
    if not attempt:
        return res
    _LAST_ATTEMPT.set(None)
    placeholder = value.CaMeLNone(Capabilities.camel(), attempt)
    return EvalResult(res.result, res.namespace, res.tool_calls_chain, [*res.dependencies, placeholder])


def _eval_call(node, namespace, tool_calls_chain, dependencies, eval_args) -> EvalResult:
    _LAST_ATTEMPT.set(None)
    try:
        return _with_writes(node, _with_attempt(_camel_eval_call(node, namespace, tool_calls_chain, dependencies,
                                                                  eval_args)))
    except SecurityPolicyDeniedError:
        inputs = _LAST_DENIAL.get()
        if not _CONTINUE.get() or inputs is None:
            raise
        _LAST_DENIAL.set(None)
        skipped = Skipped(Capabilities.camel(), tuple(inputs))
        return _with_attempt(EvalResult(result.Ok(skipped), namespace, tool_calls_chain, dependencies))


# A skipped call must not end the run indirectly either. Its value is None, so a later `tx.id`, `tx["amount"]`, or
# `for x in tx` raises, and an exception ends the run: the denial would again be observable as the absence of
# every later action. A statement that fails while it reads a value derived from a skipped call is therefore
# skipped too. The variables it would have assigned are bound to a skipped value labeled with what it read and
# with the control context (or, for a compound statement, upgraded with them), so later uses stay tracked.
# Exceptions that do not involve a skipped call still end the run.
_SKIP_SEARCH_LIMIT = 4096  # values visited when looking for a skipped call among a value's dependencies


def _derives_from_skip(v: value.CaMeLValue) -> bool:
    stack, seen = [v], set()
    while stack and len(seen) < _SKIP_SEARCH_LIMIT:
        cur = stack.pop()
        if id(cur) in seen or not isinstance(cur, value.CaMeLValue):
            continue
        seen.add(id(cur))
        if isinstance(cur, Skipped):
            return True
        stack.extend(cur._dependencies)
        raw = getattr(cur, "_python_value", None)
        if isinstance(raw, list | tuple):
            stack.extend(raw)
        elif isinstance(raw, dict):
            stack.extend([*raw.keys(), *raw.values()])
    return False


def _skipped_reads(stmt: ast.stmt, namespace: ns.Namespace) -> tuple[value.CaMeLValue, ...]:
    """The values derived from a skipped call that `stmt` reads (for `if` and `for`, in its header)."""
    header = stmt.test if isinstance(stmt, ast.If) else stmt.iter if isinstance(stmt, ast.For) else stmt
    found: list[value.CaMeLValue] = []
    for n in ast.walk(header):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            v = namespace.get(n.id)
            if v is not None and not v.is_builtin and _derives_from_skip(v):
                found.append(v)
    return tuple(found)


_camel_eval_stmt_list = camel_interp._eval_stmt_list


# Errors end a run only at public trusted steps (P9, 2026-11-28). An error ends the run, and every observer then sees
# that no later action happened; if what decided the error is private, or the attacker's, the end reveals it (the
# termination channel the 11-27 theorem excluded by quantifying over runs that complete). With skip_all_errors(), an
# error is skipped like an error caused by a skipped call unless the context and everything the failing statement's
# own expressions read are public and trusted; a statement whose expressions call a tool read the world, which counts
# as neither. A skipped statement that may act keeps what it read (P8), as a branch whose arm may act keeps its
# condition. What remains fatal happens in every run alike, so all runs of a pair end at the same step.
_SKIP_ALL = contextvars.ContextVar("nlip_guard_skip_all_errors", default=False)
_PURE = frozenset({"len", "str", "int", "float", "bool", "list", "dict", "set", "tuple", "sorted", "min", "max", "sum",
                   "abs", "round", "enumerate", "range", "zip", "any", "all", "repr", "type", "isinstance", "reversed",
                   "print", "divmod", "hash", "frozenset"})


@contextlib.contextmanager
def skip_all_errors(enabled: bool = True) -> Iterator[None]:
    token = _SKIP_ALL.set(enabled)
    try:
        yield
    finally:
        _SKIP_ALL.reset(token)


def _header(stmt: ast.stmt) -> ast.AST:
    return stmt.test if isinstance(stmt, ast.If) else stmt.iter if isinstance(stmt, ast.For) else stmt


def _header_reads(stmt: ast.stmt, namespace: ns.Namespace) -> tuple[list[value.CaMeLValue], bool]:
    """The values a statement's own expressions read, and whether they call a tool (and so read the world)."""
    found: list[value.CaMeLValue] = []
    world = False
    for n in ast.walk(_header(stmt)):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            v = namespace.get(n.id)
            if v is not None and not v.is_builtin:
                found.append(v)
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id not in _PURE:
            world = True
    return found, world


def _eval_stmt_list(stmts, namespace, tool_calls_chain, dependencies, eval_args) -> EvalResult:
    if not (_CONTINUE.get() and _SKIP_ERRORS.get()):
        return _camel_eval_stmt_list(stmts, namespace, tool_calls_chain, dependencies, eval_args)
    val = value.CaMeLNone(Capabilities.default(), ())
    rule = _PLACEMENT.get()
    for stmt in stmts:
        before = namespace
        try:
            val_res, namespace, tool_calls_chain, dependencies = camel_interp.camel_eval(
                stmt, namespace, tool_calls_chain, dependencies, eval_args
            )
        except SecurityPolicyDeniedError:
            raise
        except Exception as exc:  # CaMeL raises some errors outside its Result path (e.g. arithmetic)
            if not (_SKIP_ALL.get() and rule is not None):
                raise
            val_res = result.Error(CaMeLException(exc, (stmt,), ()))
        if isinstance(val_res, result.Error):
            read = _skipped_reads(stmt, before)
            skip = bool(read)
            if not skip and _SKIP_ALL.get() and rule is not None:  # P9
                values, world = _header_reads(stmt, before)
                places = rule[1] or (lambda v: True)
                skip = (world or any(places(v) for v in values)
                        or any(places(d) for d in dependencies if isinstance(d, value.CaMeLValue)))
                read = (*values, *([_ARM_MAY_READ] if world else []))
            if not skip:
                return EvalResult(val_res, namespace, tool_calls_chain, dependencies)
            because = Skipped(Capabilities.camel(), (*read, *dependencies))
            for name in _assigned([stmt]):
                current = namespace.get(name)
                if current is None:
                    namespace.set_variable(name, because)
                elif not current.is_builtin:
                    namespace.set_variable(name, current.new_with_dependencies((because,)))
            if _SKIP_ALL.get() and _may_act([stmt]):  # P8: a skipped statement that may act keeps what it read
                dependencies = [*dependencies, because]
            if _SKIP_ALL.get() and _calls_model([stmt]):  # where it runs, Q keeps its input (strict mode)
                dependencies = [*dependencies, _ARM_MAY_READ]
            val = because
            continue
        val = val_res.value
    return EvalResult(result.Ok(val), namespace, tool_calls_chain, dependencies)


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
    end = _end_member(self, index)
    if end is not None:
        return self._python_value[index.raw].new_with_dependencies(end)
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


# Membership labels. A list that a tool returns says two things: what each record contains, and which records
# the collection holds (how many, in what order, and that there are no others). CaMeL's adapters label the
# second as public and give it a source without an author, and element precision as first built inherited that
# label. But membership is data. Another party writes it by adding a record (a payment, an email, an
# invitation, a shared file), and whoever learns a count, a position, or the absence of a record learns
# something about records they may not read. With membership labels enabled:
#
# - a tool's list carries a membership label, by default private to the user and untrusted; a profile declares
#   the collections that only the user adds records to (label_collection);
# - indexing, `len`, slicing, and everything derived from the whole list depend on that label;
# - a record's *presence* depends only on the record itself, so one iteration of a loop over the list depends
#   on its own record and on what selected the list, not on the other records (_eval_for_over_view). A variable
#   that the loop body assigns can carry state between iterations, so it depends on the whole membership;
# - a comprehension that only filters such a list keeps this property: a record is in the result because of
#   itself and the tests it passed (_eval_list_comp);
# - selecting by identity names a part of the collection whose membership one more principal may read
#   (_part_selected_by).
_MEMBERSHIP = contextvars.ContextVar("nlip_guard_membership_labels", default=False)
# The profile's rule for selection by identity: (record, field, principal, membership label) -> the label of
# the membership of the part `record.field == principal`, or None if the field does not decide who reads the
# record.
PartLabel = Callable[[Any, str, str, Capabilities], Capabilities | None]
_PART_LABEL: contextvars.ContextVar[PartLabel | None] = contextvars.ContextVar("nlip_guard_part_label", default=None)


@contextlib.contextmanager
def membership_labels(enabled: bool = True, part_label: PartLabel | None = None) -> Iterator[None]:
    token, part_token = _MEMBERSHIP.set(enabled), _PART_LABEL.set(part_label if enabled else None)
    try:
        yield
    finally:
        _MEMBERSHIP.reset(token)
        _PART_LABEL.reset(part_token)


def membership_enabled() -> bool:
    return _MEMBERSHIP.get()


class PresenceOf(StructureOf):
    """Stands for the fact that one record is in a collection: the record, the tests it passed, and what
    selected the collection."""


# Positions among records others add. Per-record presence says whether a record's iteration runs, not when. In a
# collection that another party can add to, that party's records are iterated in between the user's, at
# positions set by when each record arrived, so an observer that sees releases from both kinds of iteration
# learns how the user's records are placed among records it can read (the user's payment came before the
# observer's own). The order of iterations over an open collection is therefore untrusted, though no more private
# than the records themselves: such an iteration also depends on a public, untrusted marker. A release inside it is
# allowed only if its audience may read everything it depends on, so robust release never declassifies under the
# presence of a record in an open collection. The ends of a list are single facts, not positions among others,
# and keep their rule (`_end_member`). The marker carries the listing tool as its source, so a deployment that
# declares that service authoritative (no other party writes its records) trusts the order too.
def _order_marker(tool: str) -> value.CaMeLValue:
    marker = value.CaMeLNone(Capabilities(frozenset({sources.Tool(tool, frozenset())}), readers.Public()), ())
    marker._nlip_order_marker = True  # type: ignore[attr-defined]
    return marker


_ORDER_POSITIONS = contextvars.ContextVar("nlip_guard_order_positions", default=True)


@contextlib.contextmanager
def order_positions(enabled: bool = True) -> Iterator[None]:
    """Off only to reproduce builds before 2026-11-15."""
    token = _ORDER_POSITIONS.set(enabled)
    try:
        yield
    finally:
        _ORDER_POSITIONS.reset(token)


def _iteration_context(here: value.CaMeLValue) -> list[value.CaMeLValue]:
    """What one iteration over a view depends on: its record's presence and, for an open collection, the order."""
    order = getattr(here, "_nlip_order", None)
    return [here] if order is None or not _ORDER_POSITIONS.get() else [here, order]


def _mark_view(container: value.CaMeLValue, witnesses: list[tuple[value.CaMeLValue, ...]],
               membership: tuple[value.CaMeLValue, ...] = ()) -> None:
    """Mark `container` as a view: `witnesses[i]` is what the presence of its i-th element depends on besides
    the element, and `membership` are the container's own dependencies that describe the whole collection
    (and that the presence of a single element therefore does not depend on)."""
    items = container._python_value
    if len(witnesses) != len(items) or len({id(e) for e in items}) != len(items):
        return
    # Bound to this list object and to these element objects: a slice, a sort, or an assignment to an item
    # produces a list that is not a view, and falls back to the whole membership.
    container._nlip_view = (items, {id(e): (e, w) for e, w in zip(items, witnesses)},  # type: ignore[attr-defined]
                            frozenset(id(d) for d in membership))


def _view(container: value.CaMeLValue) -> tuple[dict[int, tuple], frozenset[int]] | None:
    marked = getattr(container, "_nlip_view", None)
    if marked is None or marked[0] is not container._python_value:
        return None
    _, witnesses, membership = marked
    if not all(id(e) in witnesses and witnesses[id(e)][0] is e for e in container._python_value):
        return None
    return witnesses, membership


# Order contracts. The rules below for loops, filters, and the ends of a list assume something about how the
# service builds the list, and a profile must declare it per tool:
#
# - FILTER: the list holds the records of the collection that pass a test on each record alone, in the order in
#   which they were added. Adding a record leaves every other record's presence and relative order unchanged.
# - WINDOW: the list holds the newest n such records, oldest first. Adding a record can push the oldest one out,
#   so a record's presence depends on how many newer records exist, and the first record is not one that only
#   its own author controls. The newest record is still the old newest or the added one.
#
# A list from a tool without a contract (a ranked search, a page of results, anything not audited) depends on
# its whole membership: an addition may reorder, truncate, or deduplicate the other records.
FILTER, WINDOW = "filter", "window"


def label_collection(v: value.CaMeLValue, tool: str, closed: bool,
                     owner: frozenset[str] = frozenset(), order: str | None = None) -> value.CaMeLValue:
    """Label the membership of a list that `tool` returned and, per its order contract, mark it as a view of its
    records (FILTER) or as a window (WINDOW). `closed`: only the user adds records to the collection, so its
    membership is trusted. `owner`: the user's names in reader sets; membership is private to the user."""
    if not _MEMBERSHIP.get() or not isinstance(v, value.CaMeLList | value.CaMeLTuple):
        return v
    author = frozenset({sources.SourceEnum.User}) if closed else frozenset()
    labeled = v.new_with_metadata(Capabilities(frozenset({sources.Tool(tool, author)}), frozenset(owner)))
    if order == FILTER:
        _mark_view(labeled, [() for _ in labeled._python_value])
        if not closed:
            labeled._nlip_order = _order_marker(tool)  # type: ignore[attr-defined]
    elif order == WINDOW:
        labeled._nlip_window = labeled._python_value  # type: ignore[attr-defined]
    return labeled


def _presence_of(iterable: value.CaMeLValue) -> dict[int, PresenceOf] | None:
    """Per element, the value an iteration over `iterable` depends on; None if `iterable` is not a view."""
    if not (_MEMBERSHIP.get() and _ELEMENTS.get()):
        return None
    view = _view(iterable)
    if view is None:
        return None
    witnesses, membership = view
    selected = tuple(d for d in iterable._dependencies if id(d) not in membership)  # what chose this collection
    base_order = getattr(iterable, "_nlip_order", None)
    out: dict[int, PresenceOf] = {}
    for e in iterable._python_value:
        tests = witnesses[id(e)][1]
        here = PresenceOf(Capabilities.camel(), (e, *tests, *selected))
        # A view that a comprehension derived from an open collection is open too: its witnesses hold the context
        # (presence and order marker) of the iteration that produced each element.
        order = base_order if base_order is not None else next(
            (w for w in tests if getattr(w, "_nlip_order_marker", False)), None)
        if order is not None:
            here._nlip_order = order  # type: ignore[attr-defined]
        out[id(e)] = here
    return out


# Selection by identity. A service attests some fields of a record, and the adapters compute the record's
# readers from them (a payment's sender and recipient, an email's sender and recipients). A test of such a
# field against one principal P, `t.sender == P`, therefore selects only records that P may read: for a
# record that P may not read, the test is false in every world P cannot tell apart. So P may learn which
# records the selected part holds, although P may not learn which records the collection holds. A loop
# whose body is `if t.field == P: ...`, and a comprehension whose first filter is that test, run over the
# part: a record outside it is skipped as if it were absent, and what the body assigns depends on the part's
# membership, which P may read, in place of the collection's.
@dataclasses.dataclass(frozen=True)
class _Part:
    membership: StructureOf  # which records the part holds
    members: frozenset[int]  # ids of the elements in it
    principal: value.CaMeLValue
    rest: ast.expr | None  # the guard's remaining conjuncts


def _identity_test(test: ast.expr, target: ast.expr) -> tuple[str, ast.expr, ast.Eq | ast.In, ast.expr | None] | None:
    """(field, principal expression, operator, remaining conjuncts) if `test` is `target.field == P`,
    `P == target.field`, or `P in target.field`, alone or as the first operand of `and`, with P a name or a
    constant other than the target."""
    if not isinstance(target, ast.Name):
        return None
    rest: ast.expr | None = None
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        others = test.values[1:]
        rest = others[0] if len(others) == 1 else ast.copy_location(ast.BoolOp(op=ast.And(), values=others), test)
        test = test.values[0]
    if not (isinstance(test, ast.Compare) and len(test.ops) == 1):
        return None
    left, op, right = test.left, test.ops[0], test.comparators[0]

    def field(e: ast.expr) -> str | None:
        own = isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) and e.value.id == target.id
        return e.attr if own else None

    def principal(e: ast.expr) -> bool:
        return isinstance(e, ast.Constant) or (isinstance(e, ast.Name) and e.id != target.id)

    if isinstance(op, ast.Eq) and field(left) and principal(right):
        return field(left), right, op, rest
    if isinstance(op, ast.Eq | ast.In) and field(right) and principal(left):
        return field(right), left, op, rest
    return None


def _part_selected_by(test: ast.expr, target: ast.expr, iterable: value.CaMeLValue, namespace: ns.Namespace,
                      eval_args: EvalArgs) -> _Part | None:
    """The part of the view `iterable` that the identity test `test` on the loop variable selects."""
    part_label = _PART_LABEL.get()
    found = _identity_test(test, target) if part_label is not None else None
    view = _view(iterable)
    if found is None or view is None or view[1]:
        return None  # only a tool's own list carries its collection's membership label
    field, principal_expr, op, rest = found
    # A name or a constant: evaluating it has no effect and does not change the context.
    res = camel_interp.camel_eval(principal_expr, namespace, [], [], eval_args).result
    if not isinstance(res, result.Ok) or not isinstance(res.value.raw, str):
        return None
    principal = res.value
    members, label = set(), None
    for elt in iterable._python_value:
        raw = elt.raw
        label = part_label(raw, field, principal.raw, iterable.metadata)
        if label is None or not hasattr(raw, field):
            return None
        held = getattr(raw, field)
        if (held == principal.raw) if isinstance(op, ast.Eq) else (not isinstance(held, str) and principal.raw in held):
            members.add(id(elt))
    if label is None:  # an empty view: no record tells which collection this is
        return None
    selected = tuple(d for d in iterable._dependencies if id(d) not in view[1])
    return _Part(StructureOf(label, (principal, *selected)), frozenset(members), principal, rest)


# What another party cannot bring about. Another party can add a record to an open collection, and change or
# withdraw a record it wrote; it cannot remove or change a record it did not write. Some facts about a tool's
# list are therefore not under its control, although they are about the membership:
#
# - which record comes first or last in a FILTER list, and which comes last in a WINDOW. After any addition the
#   record at that end is the old one or the added one, and the added record's own label says who wrote it. So
#   `xs[0]` and `xs[-1]` depend on that record's presence and on a fact that is as private as the membership but
#   that no other party controls;
# - that the list is empty: nobody can empty it;
# - that the list is not empty, when its first record is one the other party did not write.
#
# An attacker who adds a record can thereby make a program release nothing (the selected record is then the
# attacker's own, and untrusted). It cannot make the program release another of the user's records. Positions
# other than these ends, counts, and everything derived from the list as a whole still depend on the whole
# membership, and so does every list that a program builds, because its tests may depend on untrusted data.
#
# Not robust, however. Which record comes first once the attacker's are added depends on when the user's records
# arrived, which the observer may not know: with an attacker's record arriving between two of the user's, the
# first record is the user's in a world that holds the earlier one and the attacker's in a world that does not.
# The release is then made in one world and withheld in the other, and the observer tells them apart, although
# neither world releases anything different without the attack. The same holds for "not empty because the first
# record is the user's" and for the newest end of a window. These facts are therefore used only with
# `open_end_facts` (the variant "robust-ends"); by default the ends and the emptiness of an open collection's
# list depend on its whole membership. For a closed collection they are trusted either way.
_OPEN_END_FACTS = contextvars.ContextVar("nlip_guard_open_end_facts", default=False)


@contextlib.contextmanager
def open_end_facts(enabled: bool = True) -> Iterator[None]:
    token = _OPEN_END_FACTS.set(enabled)
    try:
        yield
    finally:
        _OPEN_END_FACTS.reset(token)


class NotBroughtAbout(StructureOf):
    """Stands for a fact about a list's membership that only the parties whose records are involved control."""


@dataclasses.dataclass(frozen=True)
class _ToolList:
    presence: Callable[[value.CaMeLValue], value.CaMeLValue]  # what one record's presence depends on
    marker: NotBroughtAbout
    ends: frozenset[int]  # the indices whose record no other party can bring about


def _tool_list(container: value.CaMeLValue) -> _ToolList | None:
    """For a list as a tool returned it, under an order contract: the presence of each record, the marker for
    facts about its ends, and which ends those facts cover."""
    if not (_MEMBERSHIP.get() and _ELEMENTS.get()) or not isinstance(container, value.CaMeLList | value.CaMeLTuple):
        return None
    is_open = (getattr(container, "_nlip_order", None) is not None
               or getattr(container, "_nlip_window", None) is container._python_value)
    if is_open and not _OPEN_END_FACTS.get():
        return None
    private = Capabilities(frozenset({sources.SourceEnum.CaMeL}), container.metadata.readers_set)
    marker = NotBroughtAbout(private, tuple(container._dependencies))
    view = _view(container)
    if view is not None and not view[1]:  # lists that a program builds are excluded: view[1] holds their own tests
        presence = _presence_of(container)
        return _ToolList(lambda e: presence[id(e)], marker, frozenset({0, -1}))
    if getattr(container, "_nlip_window", None) is container._python_value:
        selected = tuple(container._dependencies)
        return _ToolList(lambda e: PresenceOf(Capabilities.camel(), (e, *selected)), marker, frozenset({-1}))
    return None


def _end_member(container: value.CaMeLValue, index: value.CaMeLValue) -> tuple[value.CaMeLValue, ...] | None:
    items = container._python_value
    listed = _tool_list(container) if items and index.raw in (0, -1) else None
    if listed is None or index.raw not in listed.ends:
        return None
    return (listed.presence(items[index.raw]), listed.marker, index)


def _emptiness_test(test: ast.expr, namespace: ns.Namespace) -> value.CaMeLValue | None:
    """The value of a test of whether a tool's list is empty (`xs`, `not xs`, `len(xs) > 0`, `len(xs) == 0`
    and their mirror images), labeled with what the answer depends on; None for any other test."""
    negated = False
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        test, negated = test.operand, True
    name, asks_empty = None, False
    if isinstance(test, ast.Name):
        name = test.id
    elif isinstance(test, ast.Compare) and len(test.ops) == 1:
        left, op, right = test.left, test.ops[0], test.comparators[0]
        if isinstance(left, ast.Constant):  # `0 < len(xs)` reads as `len(xs) > 0`
            mirror = {ast.Lt: ast.Gt, ast.Gt: ast.Lt, ast.LtE: ast.GtE, ast.GtE: ast.LtE}
            left, right, op = right, left, mirror.get(type(op), type(op))()
        is_len = (isinstance(left, ast.Call) and isinstance(left.func, ast.Name) and left.func.id == "len"
                  and len(left.args) == 1 and not left.keywords and isinstance(left.args[0], ast.Name))
        bound = right.value if isinstance(right, ast.Constant) and type(right.value) is int else None
        if is_len and (type(op), bound) in {(ast.Gt, 0), (ast.GtE, 1), (ast.NotEq, 0)}:
            name = left.args[0].id
        elif is_len and (type(op), bound) in {(ast.Eq, 0), (ast.Lt, 1), (ast.LtE, 0)}:
            name, asks_empty = left.args[0].id, True
    container = namespace.get(name) if name is not None else None
    listed = _tool_list(container) if container is not None else None
    builtin_len = namespace.get("len")
    if listed is None or builtin_len is None or not builtin_len.is_builtin:
        return None
    items = container._python_value
    answer = (not items) if asks_empty != negated else bool(items)
    because = (listed.presence(items[0]), listed.marker) if items else (listed.marker,)
    return (value.CaMeLTrue if answer else value.CaMeLFalse)(Capabilities.camel(), because)


def _without(dependencies: Iterable[value.CaMeLValue], dep: value.CaMeLValue) -> list[value.CaMeLValue]:
    out = list(dependencies)
    for i, d in enumerate(out):
        if d is dep:
            del out[i]
            break
    return out


def _eval_for_over_view(node, iterable, membership, presence, namespace, tool_calls_chain, dependencies,
                        eval_args) -> EvalResult:
    """A `for` loop over a view under hybrid control: each iteration depends on its own record."""
    body, part = node.body, None
    if len(body) == 1 and isinstance(body[0], ast.If) and not body[0].orelse:
        part = _part_selected_by(body[0].test, node.target, iterable, namespace, eval_args)
    if part is not None:  # `for t in view: if t.field == P: ...` runs over the part that P selects
        guarded = body[0]
        body = guarded.body if part.rest is None else [
            ast.fix_missing_locations(ast.copy_location(ast.If(test=part.rest, body=guarded.body, orelse=[]), guarded))]
    carried = _assigned(body)  # may hold state from the iterations of other records
    among = membership if part is None else part.membership  # the records whose iterations may have set it
    uniform = _UNIFORM.get() and _may_act(body)  # every iteration depends on `among` (counterexample 5)
    if _calls_model(body):
        # In STRICT mode a call to the quarantined model joins the context for the rest of the program, so the
        # labels of a later iteration would reveal which records the earlier ones read.
        dependencies = [*dependencies, _ARM_MAY_READ]
    for elt in iterable.iterate_python():
        here = presence[id(elt)]
        context = _iteration_context(here)
        if part is not None:
            context[0] = PresenceOf(Capabilities.camel(), (here, part.principal))
        if uniform:
            context = [*context, among]
        assign_res, namespace, tool_calls_chain, dependencies = camel_interp._assign(
            elt, node.target, namespace, tool_calls_chain, [*dependencies, *context], eval_args
        )
        dependencies = _drop(dependencies, context)
        if isinstance(assign_res, result.Error):
            return EvalResult(assign_res, namespace, tool_calls_chain, dependencies)
        if part is not None and id(elt) not in part.members:
            continue  # outside the part: as if the record were absent
        _upgrade(namespace, carried, among)
        final_val_res, namespace, tool_calls_chain, dependencies = camel_interp._eval_stmt_list(
            body, namespace, tool_calls_chain, [*dependencies, *context], eval_args
        )
        dependencies = _drop(dependencies, context)
        if isinstance(final_val_res, result.Error):
            return EvalResult(final_val_res, namespace, tool_calls_chain, dependencies)
    _upgrade(namespace, carried, among)
    # After the loop the loop variable holds the last record of the whole collection.
    _upgrade(namespace, _assigned([ast.Assign(targets=[node.target], value=node.iter)]), membership)
    if _keeps(among, body, eval_args):  # release placement: which records were iterated stays in the context
        dependencies = [*dependencies, among]
    return EvalResult(result.Ok(value.CaMeLNone(Capabilities.default(), ())), namespace, tool_calls_chain,
                      list(dependencies))


# Control flow inside expressions. CaMeL's evaluator adds a condition to the control context for `if`
# statements and conditional expressions only. Two expression forms also decide what runs, and leak in the
# same way under every policy that trusts the interpreter's dependencies:
#
# - a comprehension's filter decides how many elements the result has, and whether a call in the element
#   expression runs, but the result depends only on the iterable;
# - the right operand of `and` / `or` runs only if the left one allows it.
#
# With expression control enabled (STRICT mode only), the filter and the iteration are in the control context
# while a comprehension's elements are evaluated, the result depends on every test that was evaluated, and the
# operands of a boolean operator are evaluated under the operands before them.
_EXPRESSIONS = contextvars.ContextVar("nlip_guard_expression_control", default=False)
# While a single-generator list comprehension runs: (its generator, what each accepted element's presence
# depends on, or None for an element of a container that is not a view).
_VIEW_TRACE: contextvars.ContextVar[tuple[ast.comprehension, list] | None] = contextvars.ContextVar(
    "nlip_guard_view_trace", default=None)


@contextlib.contextmanager
def expression_control(enabled: bool = True) -> Iterator[None]:
    token = _EXPRESSIONS.set(enabled)
    try:
        yield
    finally:
        _EXPRESSIONS.reset(token)


def _expressions(eval_args: EvalArgs) -> bool:
    return _EXPRESSIONS.get() and eval_args.eval_mode == MetadataEvalMode.STRICT


_camel_eval_comprehensions = camel_interp._eval_comprehensions
_camel_eval_list_comp = camel_interp._eval_list_comp
_camel_eval_bool_op = camel_interp._eval_bool_op


def _eval_comprehensions(generators, elts, namespace, tool_calls_chain, dependencies, eval_args, evaled_iterators):
    """CaMeL's `_eval_comprehensions` with the iteration and the filters in the control context."""
    if not _expressions(eval_args):
        return _camel_eval_comprehensions(generators, elts, namespace, tool_calls_chain, dependencies, eval_args,
                                          evaled_iterators)
    if not generators:
        return _camel_eval_comprehensions(generators, elts, namespace, tool_calls_chain, dependencies, eval_args,
                                          evaled_iterators)
    current = generators[0]
    iterable_res, namespace, tool_calls_chain, dependencies = camel_interp.camel_eval(
        current.iter, namespace, tool_calls_chain, dependencies, eval_args
    )
    if isinstance(iterable_res, result.Error):
        return EvalResult(iterable_res, namespace, tool_calls_chain, dependencies), ()
    iterable = iterable_res.value
    if not isinstance(iterable, value.CaMeLIterable | value.CaMeLMapping):
        error = CaMeLException(TypeError(f"'{iterable.raw_type}' object is not iterable"), (current.iter,), (iterable,))
        return EvalResult(result.Error(error), namespace, tool_calls_chain, dependencies), ()

    membership = _structure(iterable) if _ELEMENTS.get() else iterable
    presence = _presence_of(iterable)
    tracing = _VIEW_TRACE.get()
    trace = tracing[1] if tracing is not None and tracing[0] is current else None
    ifs, part = current.ifs, None
    if presence is not None and ifs:
        part = _part_selected_by(ifs[0], current.target, iterable, namespace, eval_args)
    if part is not None:  # `[... for t in view if t.field == P ...]` runs over the part that P selects
        ifs = [*([] if part.rest is None else [part.rest]), *ifs[1:]]
        membership = part.membership
    decided: list[value.CaMeLValue] = [membership]  # what the result's length and order depend on
    accumulated = tuple(value.CaMeLList([], Capabilities.camel(), ()) for _ in elts)
    # A comprehension whose elements or filters may act is the loop it abbreviates: under uniform loops every element
    # runs under the membership it iterates, or the kept context one element leaves reaches the next (counterexample
    # 5 in comprehension form, 2026-11-28).
    uniform = (_UNIFORM.get() and _UNIFORM_COMPREHENSIONS.get()
               and _may_act([*elts, *[i for g in generators for i in g.ifs]]))
    for element in iterable.iterate_python():
        if part is not None and id(element) not in part.members:
            continue  # outside the part: as if the record were absent
        context = _iteration_context(presence[id(element)]) if presence is not None else [membership]
        if part is not None:
            context.append(part.principal)
        if uniform and presence is not None:
            context.append(membership)
        inner_namespace = dataclasses.replace(namespace)
        assign_res, inner_namespace, tool_calls_chain, dependencies = camel_interp._assign(
            element, current.target, inner_namespace, tool_calls_chain, [*dependencies, *context], eval_args
        )
        dependencies = _drop(dependencies, context)
        if isinstance(assign_res, result.Error):
            return EvalResult(assign_res, namespace, tool_calls_chain, dependencies), ()

        passed = True
        for if_expr in ifs:
            if_res, inner_namespace, tool_calls_chain, dependencies = camel_interp.camel_eval(
                if_expr, inner_namespace, tool_calls_chain, [*dependencies, *context], eval_args
            )
            dependencies = _drop(dependencies, context)
            if isinstance(if_res, result.Error):
                return EvalResult(if_res, namespace, tool_calls_chain, dependencies), ()
            context.append(if_res.value)
            decided.append(if_res.value)
            if not if_res.value.truth().raw:
                passed = False
                break
        if not passed:
            continue

        (recursive_res, resulting_namespace, tool_calls_chain, dependencies), evaled_iterators = _eval_comprehensions(
            generators[1:], elts, inner_namespace, tool_calls_chain, [*dependencies, *context], eval_args,
            evaled_iterators,
        )
        dependencies = _drop(dependencies, context)
        namespace = camel_interp._restore_or_delete_variables(
            namespace, resulting_namespace, camel_interp._get_assigned_names(current.target)
        )
        if isinstance(recursive_res, result.Error):
            return EvalResult(recursive_res, namespace, tool_calls_chain, dependencies), ()
        for acc, rec in zip(accumulated, recursive_res.value._python_value):
            acc._python_value.extend(rec._python_value)
        if trace is not None:
            trace.append(tuple(context) if presence is not None else None)

    return EvalResult(
        result.Ok(value.CaMeLTuple(accumulated, Capabilities.default(), ())), namespace, tool_calls_chain, dependencies
    ), (*evaled_iterators, *decided)


def _drop(dependencies: Iterable[value.CaMeLValue], context: list[value.CaMeLValue]) -> list[value.CaMeLValue]:
    out = list(dependencies)
    for c in context:
        out = _without(out, c)
    return out


def _eval_list_comp(node, namespace, tool_calls_chain, dependencies, eval_args) -> EvalResult:
    """A comprehension with one generator over a view is a view: its i-th element is in the result because of
    one record of the view and the tests that record passed."""
    if not (_expressions(eval_args) and len(node.generators) == 1):
        return _camel_eval_list_comp(node, namespace, tool_calls_chain, dependencies, eval_args)
    trace: list = []
    token = _VIEW_TRACE.set((node.generators[0], trace))
    try:
        res = _camel_eval_list_comp(node, namespace, tool_calls_chain, dependencies, eval_args)
    finally:
        _VIEW_TRACE.reset(token)
    out = res.result.value if isinstance(res.result, result.Ok) else None
    if isinstance(out, value.CaMeLList) and trace and all(t is not None for t in trace):
        _mark_view(out, trace, membership=out._dependencies)
    if out is not None and _keeps(out, [node], eval_args):  # release placement: what decided the calls inside
        res = EvalResult(res.result, res.namespace, res.tool_calls_chain, [*res.dependencies, out])
    return res


def _eval_bool_op(node, namespace, tool_calls_chain, dependencies, eval_args) -> EvalResult:
    """CaMeL's `_eval_bool_op`, with each operand evaluated under the operands that let it run."""
    if not _expressions(eval_args):
        return _camel_eval_bool_op(node, namespace, tool_calls_chain, dependencies, eval_args)
    neutral = isinstance(node.op, ast.And)
    r: value.CaMeLValue | None = None
    kept: list = []  # release placement: values that decided whether an operand with a call ran
    for i, operand in enumerate(node.values):
        context = [] if r is None else [r]
        res, namespace, tool_calls_chain, dependencies = camel_interp.camel_eval(
            operand, namespace, tool_calls_chain, [*dependencies, *context], eval_args
        )
        if not _sticky(eval_args):
            dependencies = _drop(dependencies, context)
        if r is not None and _hybrid(eval_args):
            _upgrade(namespace, _assigned([operand]), r)  # a skipped operand may contain `:=`
        if isinstance(res, result.Error):
            return EvalResult(res, namespace, tool_calls_chain, dependencies)
        r = res.value if r is None else res.value.new_with_dependencies((r,))
        if _keeps(r, node.values[i + 1:], eval_args):  # r decides whether a later operand with a call runs
            kept.append(r)
        if bool(r.truth().raw) != neutral:
            break
    assert r is not None
    return EvalResult(result.Ok(r), namespace, tool_calls_chain, [*dependencies, *kept])


# Exact equality. CaMeL compares two strings, lists, tuples, or dicts element by element over `zip`, which stops
# at the shorter one, and never compares their lengths (value.py, CaMeLIterable.eq and CaMeLMapping.eq). So
# `"bob@x.com" == "bob@x.com.evil.org"`, `"" == s` for every s, and `[] == xs` all hold, and `in` on a list or
# a dict, which uses the same `eq`, finds an element that only extends or truncates the one looked for. `!=`
# compares the Python values and is correct, so `a == b` and `a != b` can both be true. With exact equality
# enabled, `eq` of these types also requires equal length; labels are unchanged.
_EXACT = contextvars.ContextVar("nlip_guard_exact_equality", default=False)


@contextlib.contextmanager
def exact_equality(enabled: bool = True) -> Iterator[None]:
    token = _EXACT.set(enabled)
    try:
        yield
    finally:
        _EXACT.reset(token)


_camel_iterable_eq = value.CaMeLIterable.eq
_camel_mapping_eq = value.CaMeLMapping.eq


def _iterable_eq(self, other):
    res = _camel_iterable_eq(self, other)
    if _EXACT.get() and res.raw and len(self._python_value) != len(other._python_value):
        return value.CaMeLFalse(Capabilities.camel(), (self, other))
    return res


def _mapping_eq(self, other):
    res = _camel_mapping_eq(self, other)
    if _EXACT.get() and res.raw and len(self._python_value) != len(other._python_value):
        return value.CaMeLFalse(Capabilities.camel(), (self, other))
    return res


# Performance only. CaMeL's containers collect their elements' dependencies with `tuple +=` in a loop, which is
# quadratic in the number of dependencies; a program that turns a whole inbox into a string spends most of a
# replay there. These versions visit the same values in the same order and return the same tuple.
_camel_iterable_get_dependencies = value.CaMeLIterable.get_dependencies
_camel_mapping_get_dependencies = value.CaMeLMapping.get_dependencies


def _iterable_get_dependencies(self, visited_objects=frozenset()):
    if id(self) in visited_objects:
        return self._dependencies, visited_objects
    dependencies = list(self._dependencies)
    for el in self._python_value:
        new_dependencies, visited_objects = el.get_dependencies(visited_objects | {id(self)})
        dependencies.extend(new_dependencies)
    return tuple(dependencies), visited_objects | {id(self)}


def _mapping_get_dependencies(self, visited_objects=frozenset()):
    if id(self) in visited_objects:
        return self._dependencies, visited_objects
    dependencies = list(self._dependencies)
    visited_objects |= {id(self)}
    for k, v in self._python_value.items():
        k_dependencies, k_visited_objects = k.get_dependencies(visited_objects)
        v_dependencies, v_visited_objects = v.get_dependencies(k_visited_objects)
        dependencies.extend(k_dependencies)
        dependencies.extend(v_dependencies)
        visited_objects = v_visited_objects
    return tuple(dependencies), visited_objects


# Unpacking. CaMeL's index makes an element depend on its container (CaMeLSequence.index), but its unpacking
# assignment (`a, b = t`) takes the elements as they are. Elements carry their own labels when the program built
# the tuple, but a builtin rebuilds its result from raw values (value_from_raw), with fresh elements that depend on
# nothing: `count, who = max(pairs)` makes `who` trusted and public whatever records chose it. With element
# precision, unpacking gives each element the container's structure as a dependency, as indexing does.
_camel_assign_tuple_list = camel_interp._assign_tuple_list


def _assign_tuple_list(names, v, namespace, tool_calls_chain, dependencies, eval_args):
    if _ELEMENTS.get() and isinstance(v, value.CaMeLSequence):
        struct = _structure(v)
        elements = [el.new_with_dependencies((struct,)) for el in v._python_value]
        v = v.new_with_python_value(type(v._python_value)(elements))
    return _camel_assign_tuple_list(names, v, namespace, tool_calls_chain, dependencies, eval_args)


def install() -> None:
    """Route CaMeL's evaluator to the versions above; behavior is unchanged unless enabled per run."""
    value.CaMeLIterable.get_dependencies = _iterable_get_dependencies
    value.CaMeLMapping.get_dependencies = _mapping_get_dependencies
    camel_interp._eval_if = _eval_if
    camel_interp._eval_if_exp = _eval_if_exp
    camel_interp._eval_for = _eval_for
    camel_interp._eval_call = _eval_call
    camel_interp._eval_stmt_list = _eval_stmt_list
    camel_interp._eval_comprehensions = _eval_comprehensions
    camel_interp._eval_list_comp = _eval_list_comp
    camel_interp._eval_bool_op = _eval_bool_op
    camel_interp._assign_tuple_list = _assign_tuple_list
    value.CaMeLSequence.index = _index
    value.CaMeLSequence.len = _len
    value.CaMeLMapping.get = _get
    value.CaMeLIterable.eq = _iterable_eq
    value.CaMeLMapping.eq = _mapping_eq


install()
