from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from .._charset import encode_text


_CODEPAGES = ("utf-8", "gbk", "gb18030", "utf-16le", "utf-16be", "latin-1")
_MAX_INPUT = 1_048_576


def _decode(raw: bytes, charset: str, *, repair: bool = False) -> str:
    has_bom = (charset == "utf-16le" and raw.startswith(b"\xff\xfe")) or (
        charset == "utf-16be" and raw.startswith(b"\xfe\xff")
    )
    start = 2 if has_bom else 0
    try:
        return raw[start:].decode(charset, errors="strict")
    except UnicodeDecodeError as error:
        raise ToolError(
            "invalid_codepage_bytes", charset.upper(), offset=start + error.start,
            message_key="charset_repair_decode" if repair else None,
        ) from None


def _run(*, text: str, mode: str, source: str, target: str) -> ToolResult:
    if len(text) > _MAX_INPUT:
        raise ToolError("misc_input_too_large", str(_MAX_INPUT))
    if mode == "convert_hex":
        try:
            raw = bytes.fromhex(text)
        except ValueError:
            raise ToolError("invalid_codepage_hex") from None
        text = _decode(raw, source)
    elif mode == "repair":
        if "\ufffd" in text:
            raise ToolError("irreversible_text")
        raw = encode_text(text, source, message_key="charset_repair_encode")
        text = _decode(raw, target, repair=True)
    else:
        encode_text(text, source, message_key="charset_source_check")
    output = encode_text(text, target)
    return {"ok": True, "data": {"text": text, "hex": output.hex()}}


SPEC = ToolSpec(
    id="misc.codepage",
    group="misc",
    name_zh="字符集转换与乱码修复",
    name_en="Code-page conversion and mojibake repair",
    params=(
        ParamSpec(
            "text", "text", required=False, default="",
            label_zh="文本或十六进制字节", label_en="Text or hexadecimal bytes",
        ),
        ParamSpec(
            "mode", "enum", required=False, default="convert",
            choices=("convert", "convert_hex", "repair"),
            label_zh="操作", label_en="Operation",
        ),
        ParamSpec(
            "source", "enum", required=False, default="utf-8", choices=_CODEPAGES,
            label_zh="源字符集（修复时为错误字符集）", label_en="Source charset (wrong charset for repair)",
        ),
        ParamSpec(
            "target", "enum", required=False, default="utf-8", choices=_CODEPAGES,
            label_zh="目标字符集（修复时为原字符集）", label_en="Target charset (original charset for repair)",
        ),
    ),
    run=_run,
)
