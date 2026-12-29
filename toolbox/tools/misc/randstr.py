import secrets
import string

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec


_ALPHABETS = {
    "letters": string.ascii_letters,
    "digits": string.digits,
    "lower": string.ascii_lowercase,
    "upper": string.ascii_uppercase,
    "alphanumeric": string.ascii_letters + string.digits,
    "symbols": string.punctuation,
    "hex": "0123456789abcdef",
    "base64": string.ascii_letters + string.digits + "+/",
    "all_chars": string.ascii_letters + string.digits + string.punctuation,
}


def _run(*, length: int, charset: str) -> ToolResult:
    if length < 0:
        raise ToolError("randstr_invalid_length")
    if length > 1_048_576:
        raise ToolError("randstr_length_too_large")
    alphabet = _ALPHABETS[charset]
    value = "".join(secrets.choice(alphabet) for _ in range(length))
    return {"ok": True, "data": value}


SPEC = ToolSpec(
    id="misc.randstr",
    group="misc",
    name_zh="安全随机字符串",
    name_en="Secure random string",
    params=(
        ParamSpec(
            "length", "int", required=False, default=16,
            label_zh="长度（0 到 1048576）", label_en="Length (0 to 1048576)",
        ),
        ParamSpec(
            "charset", "enum", required=False, default="alphanumeric",
            choices=tuple(_ALPHABETS), label_zh="字符集", label_en="Character set",
        ),
    ),
    run=_run,
)
