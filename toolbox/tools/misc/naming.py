import re

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec


_STYLES = (
    "snake_case", "camelCase", "PascalCase", "kebab-case", "CONSTANT_CASE", "Title Case",
)
_MAX_INPUT = 4096


def _words(text: str) -> list[str]:
    if len(text) > _MAX_INPUT:
        raise ToolError("misc_input_too_large", str(_MAX_INPUT))
    if re.search(r"[^\w\s-]", text):
        raise ToolError("invalid_name")
    result = []
    for chunk in re.findall(r"[^\W_]+", text):
        start = 0
        for index in range(1, len(chunk)):
            previous, current = chunk[index - 1], chunk[index]
            acronym_end = previous.isupper() and chunk[index + 1:index + 2].islower()
            capital = current.isupper() and (previous.islower() or acronym_end)
            if capital or current.isdigit() != previous.isdigit():
                result.append(chunk[start:index].lower())
                start = index
        result.append(chunk[start:].lower())
    if not result:
        raise ToolError("invalid_name")
    return result


def _render(words: list[str], target: str) -> str:
    if target == "snake_case":
        return "_".join(words)
    if target == "kebab-case":
        return "-".join(words)
    if target == "CONSTANT_CASE":
        return "_".join(word.upper() for word in words)
    capitalized = [word.capitalize() for word in words]
    if target == "camelCase":
        capitalized[0] = words[0]
    separator = " " if target == "Title Case" else ""
    return separator.join(capitalized)


def _run(*, text: str, target: str) -> ToolResult:
    return {"ok": True, "data": _render(_words(text), target)}


SPEC = ToolSpec(
    id="misc.naming",
    group="misc",
    name_zh="命名风格互转",
    name_en="Naming-style converter",
    params=(
        ParamSpec("text", "string", label_zh="名称", label_en="Name"),
        ParamSpec(
            "target", "enum", required=False, default="camelCase", choices=_STYLES,
            label_zh="输出风格", label_en="Output style",
        ),
    ),
    run=_run,
)
