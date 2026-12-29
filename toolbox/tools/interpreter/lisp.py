import operator
import re
from collections import ChainMap
from dataclasses import dataclass
from itertools import islice

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import MAX_PROGRAM_LENGTH, validate_step_limit


_MAX_DEPTH = 256
_MAX_DIGITS = 1000
_INTEGER_LIMIT = 10 ** _MAX_DIGITS
_TOKEN = re.compile(r";[^\r\n]*|[()]|[^\s();]+")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_?!-]*")
_OPERATORS = {
    "+": operator.add, "-": operator.sub, "*": operator.mul,
    "/": operator.floordiv, "%": operator.mod,
    "=": operator.eq, "<": operator.lt, "<=": operator.le,
    ">": operator.gt, ">=": operator.ge,
}
_Form = int | str | list["_Form"]


def _parse(program: str) -> list[_Form]:
    if len(program) > MAX_PROGRAM_LENGTH:
        raise ToolError("lisp_input_too_large")
    stack: list[list[_Form]] = [[]]
    for match in _TOKEN.finditer(program):
        token = match.group()
        if token.startswith(";"):
            continue
        if token == "(":
            if len(stack) > _MAX_DEPTH:
                raise ToolError("lisp_depth_limit")
            stack.append([])
        elif token == ")":
            if len(stack) == 1:
                raise ToolError("invalid_lisp")
            form = stack.pop()
            stack[-1].append(form)
        elif re.fullmatch(r"[+-]?[0-9]+", token):
            if len(token.lstrip("+-")) > _MAX_DIGITS:
                raise ToolError("lisp_number_too_large")
            stack[-1].append(int(token))
        elif token in _OPERATORS or _NAME.fullmatch(token):
            stack[-1].append(token)
        else:
            raise ToolError("invalid_lisp")
    if len(stack) != 1 or not stack[0]:
        raise ToolError("invalid_lisp")
    return stack[0]


def _binding_name(value: _Form) -> str:
    if not isinstance(value, str) or value in _OPERATORS or value in ("if", "define", "lambda"):
        raise ToolError("invalid_lisp")
    return value


def _parameters(forms: list[_Form]) -> tuple[str, ...]:
    names = tuple(_binding_name(form) for form in forms)
    if len(set(names)) != len(names):
        raise ToolError("invalid_lisp")
    return names


@dataclass(frozen=True)
class _Closure:
    params: tuple[str, ...]
    body: list[_Form]
    environment: ChainMap


_Value = int | str | _Closure


def _integer(value: _Value) -> int:
    if not isinstance(value, int):
        raise ToolError("lisp_expected_integer")
    return value


def _apply_operator(name: str, arguments: list[_Value]) -> int:
    if not arguments:
        if name in ("+", "*"):
            return 0 if name == "+" else 1
        raise ToolError("lisp_arity")
    if name == "-" and len(arguments) == 1:
        return -_integer(arguments[0])
    if name == "/" and len(arguments) < 2:
        raise ToolError("lisp_arity")
    if name not in ("+", "-", "*", "/") and len(arguments) != 2:
        raise ToolError("lisp_arity")
    operation = _OPERATORS[name]
    values = map(_integer, arguments)
    result = next(values)
    for value in values:
        if name in ("/", "%") and value == 0:
            raise ToolError("lisp_division_zero")
        result = operation(result, value)
        if abs(result) >= _INTEGER_LIMIT:
            raise ToolError("lisp_number_too_large")
    return int(result)


class _Evaluator:
    def __init__(self, step_limit: int):
        self.step_limit = step_limit
        self.steps = 0

    def evaluate(self, form: _Form, environment: ChainMap, depth: int = 0) -> _Value:
        if depth > _MAX_DEPTH:
            raise ToolError("lisp_depth_limit")
        while True:
            self.steps += 1
            if self.steps > self.step_limit:
                raise ToolError("interpreter_step_limit", str(self.step_limit))
            if isinstance(form, int):
                return form
            if isinstance(form, str):
                try:
                    return environment[form]
                except KeyError:
                    raise ToolError("lisp_unknown_name", form) from None
            if not form:
                raise ToolError("invalid_lisp")
            head = form[0]
            if head == "if":
                if len(form) != 4:
                    raise ToolError("invalid_lisp")
                condition = self.evaluate(form[1], environment, depth + 1)
                form = form[2] if _integer(condition) else form[3]
                continue
            if head == "lambda":
                if len(form) < 3 or not isinstance(form[1], list):
                    raise ToolError("invalid_lisp")
                return _Closure(_parameters(form[1]), form[2:], environment)
            if head == "define":
                if len(form) < 3:
                    raise ToolError("invalid_lisp")
                target = form[1]
                if isinstance(target, list) and target:
                    name = _binding_name(target[0])
                    value = _Closure(_parameters(target[1:]), form[2:], environment)
                elif len(form) == 3:
                    name = _binding_name(target)
                    value = self.evaluate(form[2], environment, depth + 1)
                else:
                    raise ToolError("invalid_lisp")
                environment[name] = value
                return value

            function = self.evaluate(head, environment, depth + 1)
            if isinstance(function, int):
                raise ToolError("lisp_not_callable")
            if isinstance(function, _Closure) and len(function.params) != len(form) - 1:
                raise ToolError("lisp_arity")
            arguments = [self.evaluate(arg, environment, depth + 1) for arg in islice(form, 1, None)]
            if isinstance(function, str):
                return _apply_operator(function, arguments)
            bindings = dict(zip(function.params, arguments, strict=True))
            environment = function.environment.new_child(bindings)
            for statement in islice(function.body, len(function.body) - 1):
                self.evaluate(statement, environment, depth + 1)
            form = function.body[-1]


def _run(*, program: str, step_limit: int) -> ToolResult:
    evaluator = _Evaluator(validate_step_limit(step_limit))
    environment = ChainMap({name: name for name in _OPERATORS})
    for form in _parse(program):
        result = evaluator.evaluate(form, environment)
    output = result if isinstance(result, int) else "<procedure>"
    return {"ok": True, "data": {"result": output, "steps": evaluator.steps}}


SPEC = ToolSpec(
    id="interpreter.lisp",
    group="interpreter",
    name_zh="mini-Lisp 解释器",
    name_en="mini-Lisp interpreter",
    params=(
        ParamSpec("program", "text", label_zh="mini-Lisp 程序", label_en="mini-Lisp program"),
        ParamSpec(
            "step_limit", "int", required=False, default=100000,
            label_zh="最大步数（1～10000000）", label_en="Maximum steps (1–10000000)",
        ),
    ),
    run=_run,
)
