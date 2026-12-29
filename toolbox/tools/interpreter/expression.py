import math
import re
from dataclasses import dataclass
from typing import Callable

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import MAX_PROGRAM_LENGTH, validate_step_limit


_NUMBER = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_MAX_INT_BITS = 3322


@dataclass(frozen=True)
class _Token:
    kind: str
    value: str
    position: int


@dataclass(frozen=True)
class _Function:
    minimum: int
    maximum: int | None
    call: Callable[[list[int | float]], int | float]


def _number(value: int | float) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ToolError("expression_domain")
    if isinstance(value, int) and value.bit_length() > _MAX_INT_BITS:
        raise ToolError("expression_number_too_large")
    if isinstance(value, float) and not math.isfinite(value):
        raise ToolError("expression_domain")
    return value


def _power(arguments: list[int | float]) -> int | float:
    base, exponent = arguments
    if abs(exponent) > 1000:
        raise ToolError("expression_number_too_large")
    try:
        return _number(base ** exponent)
    except (OverflowError, ValueError):
        raise ToolError("expression_domain") from None


def _round(arguments: list[int | float]) -> int | float:
    if len(arguments) == 2 and not isinstance(arguments[1], int):
        raise ToolError("expression_function", "round")
    try:
        return _number(round(*arguments))
    except (OverflowError, ValueError, TypeError):
        raise ToolError("expression_domain") from None


_FUNCTIONS: dict[str, _Function] = {
    "abs": _Function(1, 1, lambda args: _number(abs(args[0]))),
    "sqrt": _Function(1, 1, lambda args: _number(math.sqrt(args[0]))),
    "sin": _Function(1, 1, lambda args: _number(math.sin(args[0]))),
    "cos": _Function(1, 1, lambda args: _number(math.cos(args[0]))),
    "tan": _Function(1, 1, lambda args: _number(math.tan(args[0]))),
    "log": _Function(1, 2, lambda args: _number(math.log(*args))),
    "min": _Function(1, None, lambda args: _number(min(args))),
    "max": _Function(1, None, lambda args: _number(max(args))),
    "pow": _Function(2, 2, _power),
    "round": _Function(1, 2, _round),
}
_CONSTANTS: dict[str, int | float] = {"pi": math.pi, "e": math.e}


def _tokenize(program: str) -> list[_Token]:
    if len(program) > MAX_PROGRAM_LENGTH:
        raise ToolError("expression_input_too_large")
    tokens = []
    position = 0
    while position < len(program):
        character = program[position]
        if character in " \t\r":
            position += 1
            continue
        if character in "\n;":
            tokens.append(_Token("separator", character, position))
            position += 1
            continue
        number = _NUMBER.match(program, position)
        if number:
            value = number.group()
            if len(value) > 128:
                raise ToolError("expression_number_too_large")
            tokens.append(_Token("number", value, position))
            position = number.end()
            continue
        name = _NAME.match(program, position)
        if name:
            tokens.append(_Token("name", name.group(), position))
            position = name.end()
            continue
        operator = next(
            (value for value in ("**", "+", "-", "*", "/", "%", "(", ")", ",", "=" )
             if program.startswith(value, position)),
            None,
        )
        if operator is None:
            raise ToolError("invalid_expression", str(position + 1))
        tokens.append(_Token(operator, operator, position))
        position += len(operator)
    tokens.append(_Token("eof", "", len(program)))
    return tokens


class _Parser:
    _PRECEDENCE = {"+": 10, "-": 10, "*": 20, "/": 20, "%": 20, "**": 30}

    def __init__(self, tokens: list[_Token], variables: dict[str, int | float], step_limit: int):
        self.tokens = tokens
        self.variables = variables
        self.step_limit = step_limit
        self.index = 0
        self.steps = 0

    def _tick(self) -> None:
        self.steps += 1
        if self.steps > self.step_limit:
            raise ToolError("interpreter_step_limit", str(self.step_limit))

    def _current(self) -> _Token:
        return self.tokens[self.index]

    def _peek(self, offset: int = 1) -> _Token:
        return self.tokens[min(self.index + offset, len(self.tokens) - 1)]

    def _advance(self) -> _Token:
        self._tick()
        token = self._current()
        self.index += 1
        return token

    def _expect(self, kind: str) -> _Token:
        token = self._current()
        if token.kind != kind:
            raise ToolError("invalid_expression", str(token.position + 1))
        return self._advance()

    def parse_statement(self) -> int | float:
        self._tick()
        if self._current().kind == "name" and self._peek().kind == "=":
            name = self._advance().value
            if name in _FUNCTIONS or name in _CONSTANTS:
                raise ToolError("expression_assignment", name)
            self._advance()
            value = self.parse_expression()
            self.variables[name] = _number(value)
            return value
        return self.parse_expression()

    def parse_expression(self, minimum_precedence: int = 0) -> int | float:
        left = self.parse_prefix()
        while True:
            token = self._current()
            precedence = self._PRECEDENCE.get(token.kind)
            if precedence is None or precedence < minimum_precedence:
                break
            operator = self._advance().kind
            next_minimum = precedence if operator == "**" else precedence + 1
            right = self.parse_expression(next_minimum)
            left = self._apply(operator, left, right)
        return left

    def parse_prefix(self) -> int | float:
        token = self._current()
        if token.kind in ("+", "-"):
            operator = self._advance().kind
            value = self.parse_expression(25)
            return _number(value if operator == "+" else -value)
        if token.kind == "number":
            self._advance()
            try:
                value: int | float = int(token.value) if not any(mark in token.value for mark in ".eE") else float(token.value)
            except ValueError:
                raise ToolError("invalid_expression", str(token.position + 1)) from None
            return _number(value)
        if token.kind == "name":
            name = self._advance().value
            if self._current().kind == "(":
                return self.parse_call(name, token.position)
            if name in self.variables:
                return self.variables[name]
            if name in _CONSTANTS:
                return _CONSTANTS[name]
            raise ToolError("expression_unknown_name", name)
        if token.kind == "(":
            self._advance()
            value = self.parse_expression()
            self._expect(")")
            return value
        raise ToolError("invalid_expression", str(token.position + 1))

    def parse_call(self, name: str, position: int) -> int | float:
        function = _FUNCTIONS.get(name)
        if function is None:
            raise ToolError("expression_unknown_function", name)
        self._advance()
        arguments: list[int | float] = []
        if self._current().kind != ")":
            while True:
                arguments.append(self.parse_expression())
                if self._current().kind != ",":
                    break
                self._advance()
        self._expect(")")
        if len(arguments) < function.minimum or function.maximum is not None and len(arguments) > function.maximum:
            raise ToolError("expression_function", name)
        try:
            return _number(function.call(arguments))
        except (ValueError, OverflowError, ZeroDivisionError):
            raise ToolError("expression_domain", str(position + 1)) from None

    def _apply(self, operator: str, left: int | float, right: int | float) -> int | float:
        try:
            if operator == "+":
                return _number(left + right)
            if operator == "-":
                return _number(left - right)
            if operator == "*":
                return _number(left * right)
            if operator == "/":
                if right == 0:
                    raise ToolError("expression_division_zero")
                return _number(left / right)
            if operator == "%":
                if right == 0:
                    raise ToolError("expression_division_zero")
                return _number(left % right)
            return _power([left, right])
        except ToolError:
            raise
        except (OverflowError, ValueError, ZeroDivisionError):
            raise ToolError("expression_domain") from None


def _run(*, program: str, step_limit: int) -> ToolResult:
    step_limit = validate_step_limit(step_limit)
    tokens = _tokenize(program)
    variables: dict[str, int | float] = {}
    parser = _Parser(tokens, variables, step_limit)
    result: int | float | None = None
    while parser._current().kind != "eof":
        while parser._current().kind == "separator":
            parser._advance()
        if parser._current().kind == "eof":
            break
        result = parser.parse_statement()
        if parser._current().kind not in ("separator", "eof"):
            token = parser._current()
            raise ToolError("invalid_expression", str(token.position + 1))
    if result is None:
        raise ToolError("invalid_expression", "1")
    return {"ok": True, "data": {"result": result, "variables": variables, "steps": parser.steps}}


SPEC = ToolSpec(
    id="interpreter.expression",
    group="interpreter",
    name_zh="表达式求值器",
    name_en="Expression evaluator",
    params=(
        ParamSpec("program", "text", label_zh="表达式或赋值语句", label_en="Expression or assignment statements"),
        ParamSpec(
            "step_limit", "int", required=False, default=10000,
            label_zh="最大步数（1～10000000）", label_en="Maximum steps (1–10000000)",
        ),
    ),
    run=_run,
)
