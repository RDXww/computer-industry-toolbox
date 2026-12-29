from collections.abc import Callable

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec


TEXT_PARAM = ParamSpec("text", "text", label_zh="输入文本", label_en="Input text")
CODEC_PARAMS = (
    TEXT_PARAM,
    ParamSpec(
        "mode", "enum", required=False, default="encode", choices=("encode", "decode"),
        label_zh="转换方向", label_en="Mode",
    ),
)


def codec_spec(
    key: str,
    name_zh: str,
    name_en: str,
    encode: Callable[[str], str],
    decode: Callable[[str], str],
) -> ToolSpec:
    def run(*, text: str, mode: str) -> ToolResult:
        try:
            output = encode(text) if mode == "encode" else decode(text)
        except UnicodeDecodeError:
            raise ToolError("invalid_utf8") from None
        except UnicodeEncodeError:
            # 必须位于通用 ValueError 之前：UnicodeEncodeError 是 ValueError 的子类。
            raise ToolError("invalid_utf8") from None
        except ValueError:
            raise ToolError(f"invalid_{key}") from None
        return {"ok": True, "data": output}

    return ToolSpec(f"encoding.{key}", "encoding", name_zh, name_en, CODEC_PARAMS, run)
