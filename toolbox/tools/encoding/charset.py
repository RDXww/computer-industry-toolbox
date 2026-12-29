from codecs import BOM_UTF16_BE, BOM_UTF16_LE

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from .._charset import encode_text
from ._shared import TEXT_PARAM


_CHARSETS = ("utf-8", "gbk", "utf-16", "latin-1")


def _decode(raw: bytes, charset: str, *, repair: bool = False) -> str:
    if charset == "utf-16" and not raw.startswith((BOM_UTF16_LE, BOM_UTF16_BE)):
        raise ToolError("missing_utf16_bom")
    try:
        return raw.decode(charset, errors="strict")
    except UnicodeDecodeError as error:
        raise ToolError(
            "invalid_charset_bytes", charset.upper(), offset=error.start,
            message_key="charset_repair_decode" if repair else None,
        ) from None


def _run(*, text: str, mode: str, source: str, target: str) -> ToolResult:
    if mode == "convert_hex":
        try:
            raw = bytes.fromhex(text)
        except ValueError:
            raise ToolError("invalid_hex", message_key="invalid_codepage_hex") from None
        if not raw:
            raise ToolError("invalid_hex", message_key="invalid_codepage_hex")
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
    id="encoding.charset",
    group="encoding",
    name_zh="字符集转换与乱码修复",
    name_en="Charset conversion and text repair",
    params=(
        TEXT_PARAM,
        ParamSpec(
            "mode", "enum", required=False, default="convert",
            choices=("convert", "convert_hex", "repair"), label_zh="操作", label_en="Operation",
        ),
        ParamSpec(
            "source", "enum", required=False, default="gbk", choices=_CHARSETS,
            label_zh="源字符集（修复时为误用的字符集）", label_en="Source (incorrect charset for repair)",
        ),
        ParamSpec(
            "target", "enum", required=False, default="utf-8", choices=_CHARSETS,
            label_zh="目标字符集（修复时为原始字符集）", label_en="Target (original charset for repair)",
        ),
    ),
    run=_run,
)
