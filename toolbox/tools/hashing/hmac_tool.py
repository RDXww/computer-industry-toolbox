import hmac

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import ALGORITHM_PARAM, TEXT_PARAM, utf8


def _run(*, text: str, key: str, algorithm: str) -> ToolResult:
    try:
        digest = hmac.digest(utf8(key), utf8(text), algorithm)
    except ValueError:
        raise ToolError("digest_unavailable", algorithm) from None
    return {"ok": True, "data": digest.hex()}


SPEC = ToolSpec(
    id="hash.hmac",
    group="hash",
    name_zh="HMAC 消息认证码",
    name_en="HMAC message authentication code",
    params=(
        TEXT_PARAM,
        ParamSpec("key", "secret", label_zh="密钥（UTF-8）", label_en="Key (UTF-8)"),
        ALGORITHM_PARAM,
    ),
    run=_run,
)
