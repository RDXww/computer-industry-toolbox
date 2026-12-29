import re
import uuid

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec


_HEX_RE = re.compile(r"^[0-9a-fA-F]{32}\Z")
_HYPHEN_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}"
    r"-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\Z"
)
_URN_PREFIX = "urn:uuid:"


def _run(*, value: str) -> ToolResult:
    text = value.strip()
    # 兼容 urn:uuid: 前缀与花括号的任意组合顺序，两者都只允许出现一次。
    for _ in range(2):
        if text.lower().startswith(_URN_PREFIX):
            text = text[len(_URN_PREFIX):]
        if text.startswith("{") and text.endswith("}") and len(text) >= 3:
            text = text[1:-1]
    if text.startswith("{") or text.endswith("}"):
        raise ToolError("invalid_uuid", "value")

    if not (_HEX_RE.fullmatch(text) or _HYPHEN_RE.fullmatch(text)):
        raise ToolError("invalid_uuid", "value")

    parsed = uuid.UUID(text)
    canonical = str(parsed)
    return {
        "ok": True,
        "data": {
            "valid": True,
            "canonical": canonical,
            "hex": parsed.hex,
            "urn": parsed.urn,
            "braced": "{" + canonical + "}",
            "version": parsed.version,
            "variant": parsed.variant,
            "rfc4122_variant": parsed.variant == uuid.RFC_4122,
            "nil": parsed.int == 0,
            "max": parsed.int == (1 << 128) - 1,
        },
    }


SPEC = ToolSpec(
    id="misc.uuid",
    group="misc",
    name_zh="UUID 解析与校验",
    name_en="UUID parser and validator",
    params=(
        ParamSpec(
            "value", "text",
            label_zh="UUID 字符串", label_en="UUID string",
        ),
    ),
    run=_run,
)
