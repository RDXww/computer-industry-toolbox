import json
import math
import time
from datetime import datetime, timezone

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._base64url import decode_text


_MAX_TOKEN = 1_048_576
_CLAIMS = ("iat", "exp", "nbf")
_UTC_FORMAT = "%Y-%m-%dT%H:%M:%S"


def _reject_constant(value: str):
    raise ValueError(f"invalid JSON constant: {value}")


def _finite_float(token: str) -> float:
    # 1e400 / 1e309 等指数溢出会得到 inf，且不触发 parse_constant；
    # 显式拒绝非有限浮点，使其落入 invalid_jwt_json，而不是序列化阶段的 invalid_result/500。
    number = float(token)
    if not math.isfinite(number):
        raise ValueError(f"non-finite JSON number: {token}")
    return number


def _claim_time(value):
    """把 Unix 秒（允许小数）格式化为 UTC 与本机时区 ISO 字符串。"""
    utc_text = local_text = None
    try:
        instant = datetime.fromtimestamp(value, timezone.utc)
        if instant.microsecond:
            utc_text = (
                instant.strftime(_UTC_FORMAT)
                + f".{instant.microsecond // 1000:03d}+00:00"
            )
        else:
            utc_text = instant.strftime(_UTC_FORMAT) + "Z"
        local_text = instant.astimezone().isoformat(timespec="milliseconds")
    except (OverflowError, OSError, ValueError):
        pass
    return utc_text, local_text


def _run(*, token: str) -> ToolResult:
    if len(token) > _MAX_TOKEN:
        raise ToolError("jwt_input_too_large")
    parts = token.split(".")
    if len(parts) != 3 or any(not part for part in parts):
        raise ToolError("invalid_jwt")
    try:
        header_raw = decode_text(parts[0])
        payload_raw = decode_text(parts[1])
    except ValueError:
        raise ToolError("invalid_jwt_segment") from None
    try:
        header = json.loads(
            header_raw.decode("utf-8"),
            parse_constant=_reject_constant,
            parse_float=_finite_float,
        )
        payload = json.loads(
            payload_raw.decode("utf-8"),
            parse_constant=_reject_constant,
            parse_float=_finite_float,
        )
    except (UnicodeDecodeError, ValueError):
        raise ToolError("invalid_jwt_json") from None
    if not isinstance(header, dict) or not isinstance(payload, dict):
        raise ToolError("invalid_jwt_json")

    times = []
    for claim in _CLAIMS:
        if claim in payload and isinstance(payload[claim], (int, float)) and not isinstance(
            payload[claim], bool
        ):
            value = payload[claim]
            utc_text, local_text = _claim_time(value)
            times.append(
                {"claim": claim, "value": value, "utc": utc_text, "local": local_text}
            )

    expired = None
    expires_in = None
    exp = payload.get("exp")
    if isinstance(exp, (int, float)) and not isinstance(exp, bool):
        now = time.time()
        # 比较与差值分别容错：超大整数 exp 转换浮点失败时，expired 仍按数值比较。
        try:
            expired = now >= exp
        except (OverflowError, TypeError, ValueError):
            expired = None
        try:
            delta = exp - now
            if isinstance(delta, float) and not math.isfinite(delta):
                raise OverflowError("non-finite delta")
            expires_in = delta
        except (OverflowError, TypeError, ValueError):
            # 超大整数 exp 无法转 float：退回整数秒差，保证结果仍是可序列化的数字。
            try:
                fallback = exp - int(now)
                if isinstance(fallback, float) and not math.isfinite(fallback):
                    fallback = None
                expires_in = fallback
            except (OverflowError, TypeError, ValueError):
                expires_in = None

    return {
        "ok": True,
        "data": {
            "header": header,
            "payload": payload,
            "signature": parts[2],
            "times": times,
            "expired": expired,
            "expires_in_seconds": expires_in,
        },
    }


SPEC = ToolSpec(
    id="encoding.jwt",
    group="encoding",
    name_zh="JWT 解码（不验签）",
    name_en="Decode JWT (no signature verification)",
    params=(
        ParamSpec(
            "token", "text",
            label_zh="JWT 令牌", label_en="JWT token",
        ),
    ),
    run=_run,
)
