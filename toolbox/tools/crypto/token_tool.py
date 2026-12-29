"""crypto.token：基于 ``secrets`` CSPRNG 的标准令牌/PIN/API Key 生成。

与 ``misc.randstr`` 的分工：本工具面向标准令牌/密钥材料（hex、URL-safe base64、
标准 base64、API Key、固定位数 PIN），输出字符集与长度口径符合常见鉴权场景；
``misc.randstr`` 面向“自定义字符集 + 自定义长度”的通用随机串，二者不互相替代。

所有随机数来自 ``secrets``（操作系统 CSPRNG）；PIN 使用 ``randbelow`` 并零填充，
前导零必须保留（输出为定长字符串）。
"""

from __future__ import annotations

import base64
import math
import re
import secrets

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec

KINDS = ("token_hex", "token_urlsafe", "token_base64", "pin", "api_key")
BYTE_MIN = 8
BYTE_MAX = 128
BYTE_DEFAULT = 32
PIN_MIN = 4
PIN_MAX = 12
PIN_DEFAULT = 6
PREFIX_DEFAULT_API_KEY = "sk-"
PREFIX_RE = re.compile(r"^[A-Za-z0-9_-]{1,16}$")

_PARAM_KIND = ParamSpec(
    "kind",
    "enum",
    required=False,
    default="token_hex",
    choices=KINDS,
    label_zh="令牌类型",
    label_en="Token kind",
)
_PARAM_LENGTH = ParamSpec(
    "length",
    "int",
    required=False,
    default=None,
    label_zh="长度（字节数；pin 为位数；省略时字节类默认 32、pin 默认 6）",
    label_en="Length (bytes; digits for pin; omitted: 32 bytes, 6 digits for pin)",
)
_PARAM_PREFIX = ParamSpec(
    "prefix",
    "string",
    required=False,
    default=None,
    label_zh="前缀（可选，1–16 位字母数字/_/-；api_key 默认 sk-）",
    label_en="Prefix (optional, 1–16 chars of [A-Za-z0-9_-]; api_key defaults to sk-)",
)


def _validate_prefix(prefix: str | None) -> str | None:
    if prefix is None:
        return None
    if not PREFIX_RE.fullmatch(prefix):
        # 不回显非法前缀本身（前缀虽非秘密，但避免把用户输入塞进错误消息）。
        raise ToolError("invalid_prefix", "prefix")
    return prefix


def _run(*, kind: str, length: int | None, prefix: str | None) -> ToolResult:
    if kind == "pin":
        # PIN 为定长数字，不使用 prefix：显式忽略调用方传入的 prefix
        # （不校验、不拼接、不回显），避免未使用参数的非法值导致失败或前缀泄漏。
        prefix = None
        digits = PIN_DEFAULT if length is None else length
        if not isinstance(digits, int) or not (PIN_MIN <= digits <= PIN_MAX):
            raise ToolError("invalid_pin_length", "length")
        # randbelow 保证 [0, 10^digits) 均匀；zfill 保留前导零，输出定长字符串。
        token = str(secrets.randbelow(10 ** digits)).zfill(digits)
        bytes_field = digits
        entropy_bits = digits * math.log2(10.0)
    else:
        # 前缀仅对字节类令牌生效，先校验避免非法前缀进入拼接。
        prefix = _validate_prefix(prefix)
        byte_length = BYTE_DEFAULT if length is None else length
        if not isinstance(byte_length, int) or not (BYTE_MIN <= byte_length <= BYTE_MAX):
            raise ToolError("invalid_token_length", "length")
        entropy_bits = 8 * byte_length
        if kind == "token_hex":
            body = secrets.token_hex(byte_length)
        elif kind == "token_urlsafe":
            body = secrets.token_urlsafe(byte_length)
        elif kind == "token_base64":
            body = base64.b64encode(secrets.token_bytes(byte_length)).decode("ascii")
        else:  # api_key
            if prefix is None:
                prefix = PREFIX_DEFAULT_API_KEY
            body = secrets.token_urlsafe(byte_length)
        token = f"{prefix}{body}" if prefix else body
        bytes_field = byte_length

    return {
        "ok": True,
        "data": {
            "kind": kind,
            "token": token,
            "bytes": bytes_field,
            "entropy_bits": entropy_bits,
            "prefix": prefix,
        },
    }


SPEC = ToolSpec(
    id="crypto.token",
    group="crypto",
    name_zh="安全令牌生成",
    name_en="Secure token generator",
    params=(_PARAM_KIND, _PARAM_LENGTH, _PARAM_PREFIX),
    run=_run,
)
