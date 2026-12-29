from ...core import ParamSpec, ToolResult, ToolSpec
from ._shared import TEXT_PARAM, join_lines


def _run(*, text: str, mode: str, reverse: bool) -> ToolResult:
    if mode == "character":
        output = "".join(sorted(text, reverse=reverse))
    else:
        lines = text.splitlines()
        lines.sort(key=len if mode == "length" else None, reverse=reverse)
        output = join_lines(text, lines)
    return {"ok": True, "data": output}


SPEC = ToolSpec(
    id="text.sort",
    group="text",
    name_zh="文本排序",
    name_en="Sort text",
    params=(
        TEXT_PARAM,
        ParamSpec(
            "mode", "enum", required=False, default="line", choices=("line", "character", "length"),
            label_zh="排序方式", label_en="Sort by",
        ),
        ParamSpec("reverse", "bool", required=False, default=False, label_zh="降序", label_en="Descending"),
    ),
    run=_run,
)
