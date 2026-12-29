"""crypto.totp：TOTP（RFC 6238）/ HOTP（RFC 4226）生成与校验。

仅使用标准库 ``hmac``/``hashlib``/``base64``/``struct``/``secrets``/``time``。

安全边界（重要）：本工具是**无状态**算法实现，不记录已使用的时间步或计数器，
因此**不能防止验证码重放**；调用方（服务/应用）必须自行持久化并拒绝重复使用的
步骤/计数器。生成模式返回 secret 与 otpauth URI 供绑定认证器；verify 模式绝不
回显 secret 或含 secret 的 URI。

base32 密钥：大写化、容忍省略末尾 ``=`` 填充（按 8 字符倍数补齐），但严格校验
字符集、填充位置与规范编码（末尾未使用位必须为 0）；错误 details 只给输入长度，
不回显 secret 原文。
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import re
import secrets
import struct
import time
from urllib.parse import quote

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._messages import bi

MODES = ("totp_generate", "totp_verify", "hotp_generate", "hotp_verify")
TOTP_MODES = ("totp_generate", "totp_verify")
HOTP_MODES = ("hotp_generate", "hotp_verify")
ALGORITHMS = ("sha1", "sha256", "sha512")
_DIGESTS = {"sha1": hashlib.sha1, "sha256": hashlib.sha256, "sha512": hashlib.sha512}

DEFAULT_DIGITS = 6
ALLOWED_DIGITS = (6, 8)
DEFAULT_PERIOD = 30
MIN_PERIOD = 10
MAX_PERIOD = 120
DEFAULT_WINDOW = 1
MIN_WINDOW = 0
MAX_WINDOW = 5
DEFAULT_COUNTER = 0
UINT64_MAX = (1 << 64) - 1
# Unix 秒时间戳上界取 int64 上限，保证 floor(ts/period) 仍可打包为 uint64 计数器。
MAX_TIMESTAMP = (1 << 63) - 1
DEFAULT_SECRET_BYTES = 20

_B32_RE = re.compile(r"^[A-Z2-7=]+$")
_CODE_RE = re.compile(r"^\d{6,8}$")

_PARAM_MODE = ParamSpec(
    "mode", "enum", required=False, default="totp_generate", choices=MODES,
    label_zh="模式（TOTP/HOTP 的生成或校验）",
    label_en="Mode (TOTP/HOTP generate or verify)",
)
_PARAM_SECRET = ParamSpec(
    "secret", "secret", required=False, default=None,
    label_zh="Base32 密钥（生成时留空则随机生成 20 字节；校验必填）",
    label_en="Base32 secret (leave blank to generate 20 random bytes; required for verify)",
)
_PARAM_CODE = ParamSpec(
    "code", "secret", required=False, default=None,
    label_zh="待校验验证码（6–8 位数字字符串，保留前导零；verify 模式必填）",
    label_en="Code to verify (6–8 digit string, leading zeros preserved; required in verify)",
)
_PARAM_DIGITS = ParamSpec(
    "digits", "int", required=False, default=DEFAULT_DIGITS,
    label_zh="验证码位数（仅允许 6 或 8）",
    label_en="Code digits (6 or 8 only)",
)
_PARAM_PERIOD = ParamSpec(
    "period", "int", required=False, default=DEFAULT_PERIOD,
    label_zh="TOTP 时间步长秒数（10–120，默认 30）",
    label_en="TOTP time step in seconds (10–120, default 30)",
)
_PARAM_ALGORITHM = ParamSpec(
    "algorithm", "enum", required=False, default="sha1", choices=ALGORITHMS,
    label_zh="HMAC 哈希算法",
    label_en="HMAC hash algorithm",
)
_PARAM_COUNTER = ParamSpec(
    "counter", "int", required=False, default=DEFAULT_COUNTER,
    label_zh="HOTP 计数器（非负整数，默认 0；仅 HOTP 模式使用）",
    label_en="HOTP counter (non-negative integer, default 0; HOTP modes only)",
)
_PARAM_WINDOW = ParamSpec(
    "window", "int", required=False, default=DEFAULT_WINDOW,
    label_zh="校验容差窗口（±N 个时间步/计数器，0–5，默认 1）",
    label_en="Verification window (±N steps/counters, 0–5, default 1)",
)
_PARAM_TIMESTAMP = ParamSpec(
    "timestamp", "int", required=False, default=None,
    label_zh="Unix 秒时间戳（可选，仅测试/复现；缺省取当前时间）",
    label_en="Unix timestamp in seconds (optional, for tests/reproducibility; defaults to now)",
)
_PARAM_ISSUER = ParamSpec(
    "issuer", "string", required=False, default=None,
    label_zh="签发方名称（可选，写入 otpauth URI）",
    label_en="Issuer name (optional, embedded in the otpauth URI)",
)
_PARAM_ACCOUNT = ParamSpec(
    "account", "string", required=False, default=None,
    label_zh="账户名（可选，写入 otpauth URI）",
    label_en="Account name (optional, embedded in the otpauth URI)",
)


def decode_base32_secret(value: str | None) -> bytes:
    """严格解码 Base32 密钥；失败抛 ``invalid_base32_secret``（不回显原文）。"""
    if not isinstance(value, str):
        raise ToolError("invalid_base32_secret", "secret", length=0)
    text = value.strip().upper()
    if not text or not _B32_RE.fullmatch(text):
        raise ToolError("invalid_base32_secret", "secret", length=len(value))
    core = text.rstrip("=")
    padding = len(text) - len(core)
    if padding:
        # 填充只能出现在末尾，且总长度为 8 的倍数、填充数合法（0/1/3/4/6）。
        if ("=" in core or len(text) % 8 != 0 or padding not in (1, 3, 4, 6)):
            raise ToolError("invalid_base32_secret", "secret", length=len(value))
    if not core or len(core) % 8 in (1, 3, 6):
        # 合法 Base32 核心长度模 8 只能是 0/2/4/5/7；其余无法补齐为合法编码。
        raise ToolError("invalid_base32_secret", "secret", length=len(value))
    padded = core + "=" * ((-len(core)) % 8)
    try:
        raw = base64.b32decode(padded, casefold=True)
    except (binascii.Error, ValueError):
        raise ToolError("invalid_base32_secret", "secret", length=len(value)) from None
    # 规范编码校验：拒绝末尾未使用位非零的非规范密钥（与 base64url 共享严格口径）。
    if base64.b32encode(raw).decode("ascii").rstrip("=") != core:
        raise ToolError("invalid_base32_secret", "secret", length=len(value))
    return raw


def _validate_digits(digits: int) -> None:
    if type(digits) is not int or digits not in ALLOWED_DIGITS:
        raise ToolError("invalid_digits", "digits")


def _validate_period(period: int) -> None:
    if type(period) is not int or not (MIN_PERIOD <= period <= MAX_PERIOD):
        raise ToolError("invalid_period", "period")


def _validate_window(window: int) -> None:
    if type(window) is not int or not (MIN_WINDOW <= window <= MAX_WINDOW):
        raise ToolError("invalid_window", "window")


def _validate_counter(counter: int) -> None:
    if type(counter) is not int or not (0 <= counter <= UINT64_MAX):
        raise ToolError("invalid_counter", "counter")


def _resolve_timestamp(timestamp: int | None) -> int:
    if timestamp is None:
        return int(time.time())
    if type(timestamp) is not int or not (0 <= timestamp <= MAX_TIMESTAMP):
        raise ToolError("invalid_totp_timestamp", "timestamp")
    return timestamp


def _hotp_code(key_bytes: bytes, counter: int, digits: int, algorithm: str) -> str:
    """RFC 4226 动态截断；counter 必须可打包为 8 字节大端无符号整数。"""
    message = struct.pack(">Q", counter)
    digest = hmac.new(key_bytes, message, _DIGESTS[algorithm]).digest()
    offset = digest[-1] & 0x0F
    binary = (
        ((digest[offset] & 0x7F) << 24)
        | (digest[offset + 1] << 16)
        | (digest[offset + 2] << 8)
        | digest[offset + 3]
    )
    return str(binary % (10 ** digits)).zfill(digits)


def _replay_warning() -> dict:
    return bi(
        "replay_protection_disclaimer",
        "TOTP/HOTP 是无状态算法，本工具不记录已使用的时间步或计数器，无法防止同一验证码被重放；"
        "调用方必须自行持久化已用步骤/计数器并拒绝重复使用。",
        "TOTP/HOTP are stateless; this tool does not track consumed steps or counters and cannot "
        "prevent replay. Callers must persist used steps/counters and reject reuse.",
        stateless=True,
        replay_protection=False,
    )


def _build_otpauth(mode: str, secret_b32: str, issuer: str | None, account: str | None,
                   algorithm: str, digits: int, period: int | None,
                   counter: int | None) -> str:
    # issuer/account 分别百分号编码（safe=""），再用字面 ':' 连接：
    # 两者内部出现的冒号（及 & # ? / 等）都被编码，path 中仅保留一个分隔冒号。
    issuer_part = quote(issuer, safe="") if issuer else ""
    account_part = quote(account, safe="") if account else ""
    if issuer_part and account_part:
        label = f"{issuer_part}:{account_part}"
    else:
        label = issuer_part or account_part or "toolbox"
    params = [("secret", secret_b32)]
    if issuer:
        params.append(("issuer", issuer))
    params.append(("algorithm", algorithm.upper()))
    params.append(("digits", str(digits)))
    if mode in TOTP_MODES:
        params.append(("period", str(period)))
    else:
        params.append(("counter", str(counter)))
    query = "&".join(
        f"{quote(key, safe='')}={quote(str(value), safe='')}" for key, value in params
    )
    scheme = "totp" if mode in TOTP_MODES else "hotp"
    # label 已逐段编码，这里不再对 ':' 做 safe 放行。
    return f"otpauth://{scheme}/{label}?{query}"


def _resolve_secret(secret: str | None, *, required: bool) -> tuple[bytes, str, bool]:
    """返回 (密钥字节, base32 文本, 是否为本次随机生成)。"""
    if secret is None or (isinstance(secret, str) and not secret.strip()):
        if required:
            raise ToolError("required", "secret")
        raw = secrets.token_bytes(DEFAULT_SECRET_BYTES)
        return raw, base64.b32encode(raw).decode("ascii").rstrip("="), True
    raw = decode_base32_secret(secret)
    canonical = base64.b32encode(raw).decode("ascii").rstrip("=")
    return raw, canonical, False


def _generate(*, mode: str, secret: str | None, digits: int, period: int,
              algorithm: str, counter: int, timestamp: int | None,
              issuer: str | None, account: str | None) -> ToolResult:
    _validate_digits(digits)
    if mode in TOTP_MODES:
        _validate_period(period)
        now = _resolve_timestamp(timestamp)
        step = now // period
        remaining = period - (now % period)
        next_step_at = (step + 1) * period
        used_counter = step
    else:
        _validate_counter(counter)
        remaining = None
        next_step_at = None
        used_counter = counter

    key_bytes, secret_b32, _generated = _resolve_secret(secret, required=False)
    code = _hotp_code(key_bytes, used_counter, digits, algorithm)
    uri = _build_otpauth(
        mode, secret_b32, issuer, account, algorithm, digits,
        period if mode in TOTP_MODES else None,
        used_counter if mode in HOTP_MODES else None,
    )
    data = {
        "mode": mode,
        "secret": secret_b32,
        "code": code,
        "digits": digits,
        "algorithm": algorithm,
        "counter": used_counter,
        "period": period if mode in TOTP_MODES else None,
        "remaining_seconds": remaining,
        "next_step_at": next_step_at,
        "otpauth_uri": uri,
        "replay_protection": _replay_warning(),
    }
    return {"ok": True, "data": data}


def _verify(*, mode: str, secret: str | None, code: str | None, digits: int,
            period: int, algorithm: str, counter: int, window: int,
            timestamp: int | None) -> ToolResult:
    _validate_digits(digits)
    _validate_window(window)
    if mode in TOTP_MODES:
        _validate_period(period)
        now = _resolve_timestamp(timestamp)
        base_step = now // period
        remaining = period - (now % period)
    else:
        _validate_counter(counter)
        base_step = counter
        remaining = None

    key_bytes, _secret_b32, _ = _resolve_secret(secret, required=True)

    if not isinstance(code, str) or not _CODE_RE.fullmatch(code.strip()):
        raise ToolError("invalid_totp_code", "code")
    code = code.strip()

    matched_step: int | None = None
    for delta in range(-window, window + 1):
        step = base_step + delta
        # 跳过负时间步，以及超出 uint64 可打包范围的计数器（如最大 counter 加窗口），
        # 避免 struct.pack 抛 struct.error 逃逸为 internal_error（HTTP 500）。
        if step < 0 or step > UINT64_MAX:
            continue
        candidate = _hotp_code(key_bytes, step, digits, algorithm)
        if hmac.compare_digest(candidate, code):
            matched_step = step
            break

    data = {
        "mode": mode,
        "valid": matched_step is not None,
        "matched_step": matched_step,
        "counter": base_step,
        "digits": digits,
        "algorithm": algorithm,
        "period": period if mode in TOTP_MODES else None,
        "window": window,
        "remaining_seconds": remaining,
        "replay_protection": _replay_warning(),
    }
    return {"ok": True, "data": data}


def _run(*, mode: str, secret: str | None, code: str | None, digits: int,
         period: int, algorithm: str, counter: int, window: int,
         timestamp: int | None, issuer: str | None, account: str | None) -> ToolResult:
    # 所有数值参数在入口统一做范围校验（与具体模式无关），保证越界值在任何模式下
    # 都收敛为结构化 ToolError（HTTP 400），而不是在未使用的分支里漏检或逃逸。
    _validate_digits(digits)
    _validate_period(period)
    _validate_counter(counter)
    _validate_window(window)
    if timestamp is not None:
        _resolve_timestamp(timestamp)
    if mode in TOTP_MODES or mode in HOTP_MODES:
        if mode.endswith("generate"):
            return _generate(
                mode=mode, secret=secret, digits=digits, period=period,
                algorithm=algorithm, counter=counter, timestamp=timestamp,
                issuer=issuer, account=account,
            )
        return _verify(
            mode=mode, secret=secret, code=code, digits=digits, period=period,
            algorithm=algorithm, counter=counter, window=window, timestamp=timestamp,
        )
    # 枚举参数在绑定层已拦截非法 mode；此分支仅为防御性兜底。
    raise ToolError("invalid_enum", "mode")


SPEC = ToolSpec(
    id="crypto.totp",
    group="crypto",
    name_zh="TOTP/HOTP 动态口令",
    name_en="TOTP/HOTP one-time password",
    params=(
        _PARAM_MODE,
        _PARAM_SECRET,
        _PARAM_CODE,
        _PARAM_DIGITS,
        _PARAM_PERIOD,
        _PARAM_ALGORITHM,
        _PARAM_COUNTER,
        _PARAM_WINDOW,
        _PARAM_TIMESTAMP,
        _PARAM_ISSUER,
        _PARAM_ACCOUNT,
    ),
    run=_run,
)
