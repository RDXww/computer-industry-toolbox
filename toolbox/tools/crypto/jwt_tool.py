"""crypto.jwt：JWT 解码 / HMAC 签名 / 严格校验（仅 HS256/HS384/HS512）。

安全边界：

* 只实现 HMAC 族（``HS256``/``HS384``/``HS512``），**显式拒绝** ``alg=none``
  （大小写不敏感，含 ``None``/``NONE``）以及 ``RS*``/``ES*``/``PS*`` 等一切非
  HMAC 算法（``unsupported_algorithm``），不接受空签名。
* verify 先校验算法，再对**原始 signing input（前两段的原始字节，不重新序列化）**
  做 ``hmac.compare_digest`` 常量时间比较；签名不匹配是正常结果
  ``ok:true,data.valid=false,reason="bad_signature"``（HTTP 200），不是 ToolError。
* 声明（exp/nbf/iat）类型非法或时间不满足时同样返回 ``valid:false`` 正常结果；
  只有结构/编码/JSON 无法解析、算法不受支持等“令牌本身无法处理”的情况才抛 ToolError。
* secret 只用于 HMAC 计算，绝不进入返回值、错误 details 或日志。
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import math
import re
import time

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._messages import bi

MODES = ("decode", "sign", "verify")
ALGORITHMS = ("HS256", "HS384", "HS512")
_DIGESTS = {
    "HS256": hashlib.sha256,
    "HS384": hashlib.sha384,
    "HS512": hashlib.sha512,
}
DEFAULT_ALGORITHM = "HS256"
DEFAULT_LEEWAY = 30
MIN_LEEWAY = 0
MAX_LEEWAY = 3600
MAX_TOKEN_CHARS = 1_048_576
# exp/nbf/iat 合理范围：绝对值 ≤ 10**12 秒（约覆盖公元数千年）。
# 超大整数（如 10**400）不参与浮点比较，直接按 invalid_claim 正常结果返回。
MAX_CLAIM_SECONDS = 10**12

_B64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")

_PARAM_MODE = ParamSpec(
    "mode", "enum", required=False, default="decode", choices=MODES,
    label_zh="模式（decode 仅解码 / sign 签名 / verify 验签并校验声明）",
    label_en="Mode (decode only / sign / verify signature and claims)",
)
_PARAM_TOKEN = ParamSpec(
    "token", "text", required=False, default=None,
    label_zh="JWT 令牌（decode/verify 模式必填）",
    label_en="JWT token (required in decode/verify mode)",
)
_PARAM_SECRET = ParamSpec(
    "secret", "secret", required=False, default=None,
    label_zh="HMAC 密钥（sign/verify 模式必填）",
    label_en="HMAC secret (required in sign/verify mode)",
)
_PARAM_PAYLOAD = ParamSpec(
    "payload", "text", required=False, default=None,
    label_zh="载荷 JSON 对象文本（sign 模式必填，必须是 JSON 对象）",
    label_en="Payload as a JSON object text (required in sign mode)",
)
_PARAM_ALGORITHM = ParamSpec(
    "algorithm", "enum", required=False, default=DEFAULT_ALGORITHM, choices=ALGORITHMS,
    label_zh="签名算法（sign 模式）",
    label_en="Signing algorithm (sign mode)",
)
_PARAM_VERIFY_EXP = ParamSpec(
    "verify_exp", "bool", required=False, default=True,
    label_zh="verify 时是否校验 exp 过期时间",
    label_en="Whether to check the exp claim in verify mode",
)
_PARAM_LEEWAY = ParamSpec(
    "leeway", "int", required=False, default=DEFAULT_LEEWAY,
    label_zh="时间声明容差秒数（0–3600，默认 30）",
    label_en="Clock-skew leeway in seconds (0–3600, default 30)",
)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(segment: str) -> bytes:
    if not isinstance(segment, str) or not segment or not _B64URL_RE.fullmatch(segment):
        raise ValueError("invalid base64url segment")
    padding = "=" * ((-len(segment)) % 4)
    try:
        raw = base64.urlsafe_b64decode(segment + padding)
    except (binascii.Error, ValueError):
        raise ValueError("invalid base64url padding") from None
    # 规范编码校验：拒绝末尾未使用位非零的非规范段。
    if _b64url_encode(raw) != segment:
        raise ValueError("non-canonical base64url segment")
    return raw


def _reject_constant(value: str):
    raise ValueError(f"invalid JSON constant: {value}")


def _finite_float(token: str) -> float:
    number = float(token)
    if not math.isfinite(number):
        raise ValueError(f"non-finite JSON number: {token}")
    return number


def _parse_json_object(raw: bytes) -> dict:
    try:
        value = json.loads(
            raw.decode("utf-8"),
            parse_constant=_reject_constant,
            parse_float=_finite_float,
        )
    except (UnicodeDecodeError, ValueError):
        raise ToolError("invalid_jwt_json", "token") from None
    if not isinstance(value, dict):
        raise ToolError("invalid_jwt_json", "token")
    return value


def _parse_token(token: str | None) -> tuple[list[str], dict, dict]:
    if not isinstance(token, str) or not token.strip():
        raise ToolError("required", "token")
    # 容忍复制粘贴带入的首尾空白/换行；长度上限与分段均按 strip 后计算。
    token = token.strip()
    if len(token) > MAX_TOKEN_CHARS:
        raise ToolError("jwt_input_too_large", "token")
    parts = token.split(".")
    if len(parts) != 3:
        # 签名段允许为空（alg=none 令牌需进入算法拒绝分支），但必须恰有三段。
        raise ToolError("invalid_jwt", "token")
    try:
        header = _parse_json_object(_b64url_decode(parts[0]))
        payload = _parse_json_object(_b64url_decode(parts[1]))
    except ToolError:
        raise
    except ValueError:
        raise ToolError("invalid_jwt_segment", "token") from None
    return parts, header, payload


def _require_secret(secret: str | None) -> str:
    if not isinstance(secret, str) or not secret:
        raise ToolError("required", "secret")
    return secret


def _is_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and (not isinstance(value, float) or math.isfinite(value))
    )


def _unsigned_warning() -> dict:
    return bi(
        "unsigned_token",
        "该令牌仅完成 Base64URL 解码，未验证签名，不能据此信任载荷内容。",
        "This token was decoded only; its signature was not verified, so its claims cannot be trusted.",
    )


def _decode(*, token: str | None) -> ToolResult:
    parts, header, payload = _parse_token(token)
    return {
        "ok": True,
        "data": {
            "mode": "decode",
            "header": header,
            "payload": payload,
            "signature": parts[2],
            "unsigned": _unsigned_warning(),
        },
    }


def _sign(*, secret: str | None, payload: str | None, algorithm: str) -> ToolResult:
    secret_text = _require_secret(secret)
    if not isinstance(payload, str) or not payload.strip():
        raise ToolError("required", "payload")
    try:
        claims = json.loads(
            payload, parse_constant=_reject_constant, parse_float=_finite_float
        )
    except ValueError:
        raise ToolError("invalid_jwt_json", "payload") from None
    if not isinstance(claims, dict):
        # 规范要求 payload 必须是 JSON 对象；数组/标量/null 一律拒绝。
        raise ToolError("invalid_jwt_json", "payload")

    header = {"alg": algorithm, "typ": "JWT"}
    header_segment = _b64url_encode(
        json.dumps(
            header, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
    )
    payload_segment = _b64url_encode(
        json.dumps(
            claims, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
    )
    signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
    signature = hmac.new(
        secret_text.encode("utf-8"), signing_input, _DIGESTS[algorithm]
    ).digest()
    token = f"{header_segment}.{payload_segment}.{_b64url_encode(signature)}"
    return {
        "ok": True,
        "data": {
            "mode": "sign",
            "token": token,
            "header": header,
            "payload": claims,
            "algorithm": algorithm,
        },
    }


def _claim_failure(reason: str, header: dict, payload: dict, algorithm: str | None,
                   leeway: int) -> ToolResult:
    return {
        "ok": True,
        "data": {
            "mode": "verify",
            "valid": False,
            "reason": reason,
            "algorithm": algorithm,
            "header": header,
            "payload": payload,
            "claims": payload,
            "leeway": leeway,
        },
    }


def _verify(*, token: str | None, secret: str | None, algorithm: str,
            verify_exp: bool, leeway: int) -> ToolResult:
    if type(leeway) is not int or not (MIN_LEEWAY <= leeway <= MAX_LEEWAY):
        raise ToolError("invalid_leeway", "leeway")
    secret_text = _require_secret(secret)
    parts, header, payload = _parse_token(token)

    # 1) 算法白名单：显式拒绝 none（大小写不敏感）与一切非 HMAC 算法。
    declared_alg = header.get("alg")
    if not isinstance(declared_alg, str) or declared_alg not in _DIGESTS:
        raise ToolError(
            "unsupported_algorithm", "algorithm",
            alg=declared_alg if isinstance(declared_alg, str) else "<missing>",
        )
    alg = declared_alg

    # 2) 对原始前两段字节验签（不重新序列化，避免编码差异导致误判）。
    try:
        provided_signature = _b64url_decode(parts[2])
    except ValueError:
        raise ToolError("invalid_jwt_segment", "token") from None
    signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
    expected_signature = hmac.new(
        secret_text.encode("utf-8"), signing_input, _DIGESTS[alg]
    ).digest()
    if not hmac.compare_digest(provided_signature, expected_signature):
        return _claim_failure("bad_signature", header, payload, alg, leeway)

    # 3) 声明类型与范围：exp/nbf/iat 存在时必须是数字（bool 不算，浮点须有限），
    #    且绝对值不超过 MAX_CLAIM_SECONDS；否则正常结果 invalid_claim（不依赖
    #    OverflowError，超大 int 也在比较前被拦截）。
    for claim_name in ("exp", "nbf", "iat"):
        if claim_name in payload:
            claim_value = payload[claim_name]
            if (
                not _is_number(claim_value)
                or abs(claim_value) > MAX_CLAIM_SECONDS
            ):
                return _claim_failure("invalid_claim", header, payload, alg, leeway)

    now = time.time()
    try:
        iat = payload.get("iat")
        if _is_number(iat) and iat - now > leeway:
            # iat 明显处于未来且超出时钟容差：载荷时间不一致。
            return _claim_failure("invalid_claim", header, payload, alg, leeway)

        exp = payload.get("exp")
        if verify_exp and _is_number(exp) and now >= exp + leeway:
            return _claim_failure("expired", header, payload, alg, leeway)

        nbf = payload.get("nbf")
        if _is_number(nbf) and now < nbf - leeway:
            return _claim_failure("not_before", header, payload, alg, leeway)
    except (OverflowError, TypeError, ValueError):
        # 超大整数时间声明无法参与浮点比较：按非法声明处理，不逃逸为 500。
        return _claim_failure("invalid_claim", header, payload, alg, leeway)

    return {
        "ok": True,
        "data": {
            "mode": "verify",
            "valid": True,
            "reason": None,
            "algorithm": alg,
            "header": header,
            "payload": payload,
            "claims": payload,
            "leeway": leeway,
        },
    }


def _validate_leeway(leeway: int) -> None:
    if type(leeway) is not int or not (MIN_LEEWAY <= leeway <= MAX_LEEWAY):
        raise ToolError("invalid_leeway", "leeway")


def _run(*, mode: str, token: str | None, secret: str | None, payload: str | None,
         algorithm: str, verify_exp: bool, leeway: int) -> ToolResult:
    # 容差参数在入口统一校验，任何模式下越界都返回结构化 400。
    _validate_leeway(leeway)
    if mode == "decode":
        return _decode(token=token)
    if mode == "sign":
        return _sign(secret=secret, payload=payload, algorithm=algorithm)
    return _verify(
        token=token, secret=secret, algorithm=algorithm,
        verify_exp=verify_exp, leeway=leeway,
    )


SPEC = ToolSpec(
    id="crypto.jwt",
    group="crypto",
    name_zh="JWT 解码/签名/校验（HMAC）",
    name_en="JWT decode/sign/verify (HMAC)",
    params=(
        _PARAM_MODE,
        _PARAM_TOKEN,
        _PARAM_SECRET,
        _PARAM_PAYLOAD,
        _PARAM_ALGORITHM,
        _PARAM_VERIFY_EXP,
        _PARAM_LEEWAY,
    ),
    run=_run,
)
