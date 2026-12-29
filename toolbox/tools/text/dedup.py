from ...core import ParamSpec, ToolResult, ToolSpec
from ._shared import TEXT_PARAM, join_lines


def _run(*, text: str, mode: str) -> ToolResult:
    if mode == "character":
        output = "".join(dict.fromkeys(text))
    else:
        output = join_lines(text, list(dict.fromkeys(text.splitlines())))
    return {"ok": True, "data": output}


SPEC = ToolSpec(
    id="text.dedup",
    group="text",
    name_zh="文本去重",
    name_en="Remove duplicates",
    params=(
        TEXT_PARAM,
        ParamSpec(
            "mode", "enum", required=False, default="line", choices=("line", "character"),
            label_zh="去重方式", label_en="Deduplicate by",
        ),
    ),
    run=_run,
)
