import json
import re
from collections.abc import Iterator

from ...core import ParamSpec, ToolResult, ToolSpec
from ._shared import FormatOutput, check_unicode, invalid_json, reject_constant


_WHITESPACE = re.compile(r"[ \t\n\r]*")
_SCALAR = json.JSONDecoder(parse_int=str, parse_float=str, parse_constant=reject_constant)


def _read_token(text: str, start: int) -> tuple[str, int]:
    char = text[start]
    if char in "{}[]:,":
        return char, start + 1
    value, end = _SCALAR.raw_decode(text, start)
    if char == '"':
        check_unicode(value)
        return json.dumps(value, ensure_ascii=False), end
    return text[start:end], end


def _tokens(text: str) -> Iterator[str]:
    closers = []
    state = "value"
    position = _WHITESPACE.match(text).end()
    while position < len(text):
        token, end = _read_token(text, position)
        if token in ("}", "]"):
            if not closers or token != closers[-1] or state not in ("first_key", "first_item", "after"):
                raise json.JSONDecodeError("Unexpected closing delimiter", text, position)
            closers.pop()
            state = "after"
        elif state == "after":
            if not closers or token != ",":
                raise json.JSONDecodeError("Unexpected token after value", text, position)
            state = "key" if closers[-1] == "}" else "value"
        elif state in ("first_key", "key"):
            if not token.startswith('"'):
                raise json.JSONDecodeError("Expected object key", text, position)
            state = "colon"
        elif state == "colon":
            if token != ":":
                raise json.JSONDecodeError("Expected colon", text, position)
            state = "value"
        elif token == "{":
            closers.append("}")
            state = "first_key"
        elif token == "[":
            closers.append("]")
            state = "first_item"
        elif token in (",", ":"):
            raise json.JSONDecodeError("Expected value", text, position)
        else:
            state = "after"
        yield token
        position = _WHITESPACE.match(text, end).end()
    if closers or state != "after":
        raise json.JSONDecodeError("Incomplete JSON", text, position)


def _render(text: str, mode: str) -> str | dict[str, bool]:
    output = FormatOutput()
    depth = 0
    previous = ""
    for token in _tokens(text):
        if mode == "validate":
            continue
        if mode == "format":
            closing = token in ("}", "]")
            opened = previous in ("{", "[")
            if closing:
                depth -= 1
            if previous == "," or opened != closing:
                output.write("\n" + "  " * depth)
            elif previous == ":":
                output.write(" ")
            if token in ("{", "["):
                depth += 1
            previous = token
        output.write(token)
    if mode == "validate":
        return {"valid": True}
    return output.getvalue()


def _run(*, text: str, mode: str) -> ToolResult:
    try:
        data = _render(text, mode)
    except json.JSONDecodeError as error:
        raise invalid_json(error) from None
    return {"ok": True, "data": data}


SPEC = ToolSpec(
    id="format.json",
    group="format",
    name_zh="JSON 格式化、压缩与校验",
    name_en="Format, minify and validate JSON",
    params=(
        ParamSpec("text", "text", label_zh="JSON 文本", label_en="JSON text"),
        ParamSpec(
            "mode", "enum", required=False, default="format", choices=("format", "minify", "validate"),
            label_zh="操作", label_en="Operation",
        ),
    ),
    run=_run,
)
