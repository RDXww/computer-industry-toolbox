"""crypto.pbkdf2：PBKDF2-HMAC 密码派生密钥（hash/verify 两模式）。

仅使用标准库 ``hashlib.pbkdf2_hmac`` 与 ``hmac.compare_digest``。
自描述串格式：``pbkdf2_<algorithm>$<iterations>$<salt_hex>$<dk_hex>``，
可直接作为 verify 模式的 ``stored`` 输入。

安全约定：password 只在派生时使用，绝不进入返回值、错误 details、日志或
异常消息；stored 中解析出的 salt/迭代次数/算法/派生哈希属于非秘密参数，可回显。
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._messages import bi

ALGORITHMS = ("sha256", "sha512", "sha1")
DEFAULT_ALGORITHM = "sha256"
DEFAULT_ITERATIONS = 200_000
MIN_ITERATIONS = 1_000
MAX_ITERATIONS = 10_000_000
DEFAULT_DKLEN = 32
MIN_DKLEN = 16
MAX_DKLEN = 128
DEFAULT_SALT_BYTES = 16

# 低于该迭代次数给出弱迭代警告（不报错）；建议默认值用于警告细节。
WEAK_ITERATIONS_THRESHOLD = 100_000
RECOMMENDED_ITERATIONS = 200_000

_HEX_RE = re.compile(r"^[0-9a-fA-F]*$")
# 迭代次数段限制为 1–8 位数字：上限 10,000,000 为 8 位，同时避免 Python 3.11+
# 对超长十进制字符串 int() 的位数限制 ValueError 逃逸成 internal_error/500。
_STORED_RE = re.compile(
    r"^pbkdf2_(sha1|sha256|sha512)\$(\d{1,8})\$([0-9a-fA-F]*)\$([0-9a-fA-F]+)$"
)

_PARAM_MODE = ParamSpec(
    "mode",
    "enum",
    required=False,
    default="hash",
    choices=("hash", "verify"),
    label_zh="模式（hash 派生 / verify 校验）",
    label_en="Mode (hash derive / verify check)",
)
_PARAM_PASSWORD = ParamSpec(
    "password",
    "secret",
    label_zh="密码",
    label_en="Password",
)
_PARAM_ALGORITHM = ParamSpec(
    "algorithm",
    "enum",
    required=False,
    default=DEFAULT_ALGORITHM,
    choices=ALGORITHMS,
    label_zh="哈希算法（hash 模式）",
    label_en="Hash algorithm (hash mode)",
)
_PARAM_ITERATIONS = ParamSpec(
    "iterations",
    "int",
    required=False,
    default=DEFAULT_ITERATIONS,
    label_zh="迭代次数（hash 模式，1000–10000000）",
    label_en="Iterations (hash mode, 1000–10000000)",
)
_PARAM_SALT = ParamSpec(
    "salt",
    "string",
    required=False,
    default=None,
    label_zh="盐的十六进制（可选；缺省随机 16 字节）",
    label_en="Salt as hex (optional; random 16 bytes if omitted)",
)
_PARAM_DKLEN = ParamSpec(
    "dklen",
    "int",
    required=False,
    default=DEFAULT_DKLEN,
    label_zh="派生密钥长度字节数（hash 模式，16–128）",
    label_en="Derived key length in bytes (hash mode, 16–128)",
)
_PARAM_STORED = ParamSpec(
    "stored",
    "text",
    required=False,
    default=None,
    label_zh="自描述串（verify 模式必填）",
    label_en="Self-describing string (required in verify mode)",
)


def _parse_hex_salt(value: str | None) -> bytes:
    if value is None:
        return secrets.token_bytes(DEFAULT_SALT_BYTES)
    if value == "":
        # 显式空串不等于“省略”：空盐会削弱派生，按 invalid_salt 拒绝（不回显输入）。
        raise ToolError("invalid_salt", "salt", length=0)
    if not isinstance(value, str) or not _HEX_RE.fullmatch(value) or len(value) % 2:
        # details 只允许回显 salt 输入本身（salt 非秘密）；绝不携带 password。
        details = {"salt": value} if isinstance(value, str) else {}
        raise ToolError("invalid_salt", "salt", **details)
    return bytes.fromhex(value)


def derive_key(algorithm: str, password: str, salt: bytes, iterations: int,
               dklen: int) -> bytes:
    """无范围校验的原始派生（供 KAT 与内部复用）；调用方负责参数范围校验。"""
    return hashlib.pbkdf2_hmac(
        algorithm, password.encode("utf-8"), salt, iterations, dklen
    )


def _validate_ranges(iterations: int, dklen: int) -> None:
    if not isinstance(iterations, int) or not (MIN_ITERATIONS <= iterations <= MAX_ITERATIONS):
        raise ToolError("invalid_iterations", "iterations")
    if not isinstance(dklen, int) or not (MIN_DKLEN <= dklen <= MAX_DKLEN):
        raise ToolError("invalid_dklen", "dklen")


def _hash_mode(*, password: str, algorithm: str, iterations: int, salt: str | None,
               dklen: int) -> ToolResult:
    _validate_ranges(iterations, dklen)
    salt_bytes = _parse_hex_salt(salt)
    derived = derive_key(algorithm, password, salt_bytes, iterations, dklen)
    salt_hex = salt_bytes.hex()
    hash_hex = derived.hex()
    stored = f"pbkdf2_{algorithm}${iterations}${salt_hex}${hash_hex}"

    warnings: list[dict] = []
    if iterations < WEAK_ITERATIONS_THRESHOLD:
        warnings.append(
            bi(
                "weak_iterations",
                f"迭代次数 {iterations} 低于 {WEAK_ITERATIONS_THRESHOLD} 的最低建议值，"
                "离线字典与暴力破解成本偏低；建议使用 "
                f"{RECOMMENDED_ITERATIONS} 次或更高，并按所选哈希算法与性能预算调整。",
                f"Iteration count {iterations} is below the minimum recommended "
                f"{WEAK_ITERATIONS_THRESHOLD}; offline dictionary/brute-force cost is low. "
                f"Use {RECOMMENDED_ITERATIONS} or more, tuned for the algorithm and performance budget.",
                iterations=iterations,
                minimum_recommended=WEAK_ITERATIONS_THRESHOLD,
                recommended=RECOMMENDED_ITERATIONS,
            )
        )

    return {
        "ok": True,
        "data": {
            "mode": "hash",
            "algorithm": algorithm,
            "iterations": iterations,
            "salt_hex": salt_hex,
            "dklen": dklen,
            "hash_hex": hash_hex,
            "stored": stored,
            "warnings": warnings,
        },
    }


def _verify_mode(*, password: str, stored: str | None) -> ToolResult:
    if not isinstance(stored, str) or not stored.strip():
        raise ToolError("invalid_pbkdf2_format", "stored")
    match = _STORED_RE.fullmatch(stored.strip())
    if match is None:
        raise ToolError("invalid_pbkdf2_format", "stored")
    algorithm, iterations_text, salt_hex, hash_hex = match.groups()
    try:
        iterations = int(iterations_text)
        expected = bytes.fromhex(hash_hex)
        salt_bytes = bytes.fromhex(salt_hex)
    except ValueError:
        # 奇数长度 hex 等畸形段统一为格式错误，不得逃逸为 internal_error（HTTP 500）。
        raise ToolError("invalid_pbkdf2_format", "stored") from None
    # 拒绝自描述串中超出工具允许范围的参数，避免构造超大迭代次数造成资源消耗。
    if not (MIN_ITERATIONS <= iterations <= MAX_ITERATIONS):
        raise ToolError("invalid_pbkdf2_format", "stored")
    if not (MIN_DKLEN <= len(expected) <= MAX_DKLEN):
        raise ToolError("invalid_pbkdf2_format", "stored")
    derived = derive_key(
        algorithm, password, salt_bytes, iterations, len(expected)
    )
    match_ok = hmac.compare_digest(derived, expected)
    return {
        "ok": True,
        "data": {
            "mode": "verify",
            "match": match_ok,
            "algorithm": algorithm,
            "iterations": iterations,
            "salt_hex": salt_hex,
            "dklen": len(expected),
            "hash_hex": hash_hex,
        },
    }


def _run(*, mode: str, password: str, algorithm: str, iterations: int,
         salt: str | None, dklen: int, stored: str | None) -> ToolResult:
    if mode == "verify":
        return _verify_mode(password=password, stored=stored)
    return _hash_mode(
        password=password,
        algorithm=algorithm,
        iterations=iterations,
        salt=salt,
        dklen=dklen,
    )


SPEC = ToolSpec(
    id="crypto.pbkdf2",
    group="crypto",
    name_zh="PBKDF2 密码派生密钥",
    name_en="PBKDF2 password-based key derivation",
    params=(
        _PARAM_MODE,
        _PARAM_PASSWORD,
        _PARAM_ALGORITHM,
        _PARAM_ITERATIONS,
        _PARAM_SALT,
        _PARAM_DKLEN,
        _PARAM_STORED,
    ),
    run=_run,
)
