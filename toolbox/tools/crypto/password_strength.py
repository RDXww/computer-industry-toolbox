"""crypto.password_strength：离线密码强度评估（纯标准库，不联网）。

设计口径（确定性，便于测试与审计）：

* 字符类：小写 26、大写 26、数字 10、符号 32（``string.punctuation``，
  即 ``!"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~``）；四类之外的字符（如中文）
  归入 ``other``，其池大小取“出现过的不同 other 字符数”。
* 理论熵上界：``bits = length * log2(pool_size)``，其中 ``pool_size`` 为所有
  命中字符类池大小之和（other 取不同字符数）。这是**理论上界**，不是真实熵：
  人类密码的字符分布远不均匀，也未考虑词表/模式。
* 评分 0–4：先按熵分档（<28→0；28–39.99→1；40–59.99→2；60–79.99→3；≥80→4），
  再扣分：命中常见密码直接 0 分；其余结构弱点（重复、连续序列、纯数字、纯字母、
  年份、常见替换）每条 -1，最多扣 2，最低 0。
* 估算时长：平均猜测次数按 ``2^(entropy_bits-1)``（均匀搜索的期望次数）估算，
  两档假设速率——快速离线哈希 1e10 次/秒、慢哈希 1e5 次/秒；``estimated=true``，
  未计入盐、慢哈希算法、目标算力与字典攻击，仅作量级参考。
* 所有规则 detail 只含长度、位置、类型、数量等非秘密信息，**绝不回显密码或命中子串**。
"""

from __future__ import annotations

import math
import re
import string
import sys

from ...core import ParamSpec, ToolResult, ToolSpec
from ._common_passwords import COMMON_PASSWORDS
from ._messages import bi

SYMBOLS = string.punctuation  # 32 个 ASCII 标点符号，具体集合见模块文档与 docs/CRYPTO.md
LOWER_POOL = len(string.ascii_lowercase)
UPPER_POOL = len(string.ascii_uppercase)
DIGIT_POOL = len(string.digits)
SYMBOL_POOL = len(SYMBOLS)

# 熵分档阈值（下界，含下界）。
BAND_1 = 28.0
BAND_2 = 40.0
BAND_3 = 60.0
BAND_4 = 80.0
MAX_PENALTY = 2

# 序列检测字母表：数字、小写字母、三行 QWERTY 键盘。
_SEQUENCE_ALPHABETS = (
    ("0123456789", "digit"),
    (string.ascii_lowercase, "letter"),
    ("qwertyuiop", "keyboard"),
    ("asdfghjkl", "keyboard"),
    ("zxcvbnm", "keyboard"),
)

# 常见 leet 替换归一化（仅用于命中常见词表，不修改用户输入本身）。
_LEET_TABLE = str.maketrans(
    {"@": "a", "4": "a", "3": "e", "1": "i", "0": "o",
     "$": "s", "5": "s", "7": "t", "8": "b", "!": "i"}
)
_YEAR_RE = re.compile(r"(?:19|20)\d{2}")

RATE_FAST_OFFLINE = 10_000_000_000  # 1e10/s，快速离线哈希（如未加盐 MD5/SHA1 量级）
RATE_SLOW_HASH = 100_000            # 1e5/s，慢哈希（如带盐 PBKDF2/bcrypt 量级的保守假设）

_PARAM_PASSWORD = ParamSpec(
    "password",
    "secret",
    label_zh="待评估密码",
    label_en="Password to assess",
)


def _class_stats(password: str) -> dict:
    counts = {"lower": 0, "upper": 0, "digit": 0, "symbol": 0, "other": 0}
    other_chars: set[str] = set()
    for ch in password:
        if ch in string.ascii_lowercase:
            counts["lower"] += 1
        elif ch in string.ascii_uppercase:
            counts["upper"] += 1
        elif ch in string.digits:
            counts["digit"] += 1
        elif ch in SYMBOLS:
            counts["symbol"] += 1
        else:
            counts["other"] += 1
            other_chars.add(ch)
    pools = {
        "lower": LOWER_POOL,
        "upper": UPPER_POOL,
        "digit": DIGIT_POOL,
        "symbol": SYMBOL_POOL,
        "other": len(other_chars),
    }
    classes = {}
    pool_size = 0
    for name in ("lower", "upper", "digit", "symbol", "other"):
        present = counts[name] > 0
        classes[name] = {"present": present, "pool_size": pools[name] if present else 0}
        if present:
            pool_size += pools[name]
    return {"classes": classes, "pool_size": pool_size}


def _repeated_runs(text: str) -> list[dict]:
    runs: list[dict] = []
    start = 0
    while start < len(text):
        end = start + 1
        while end < len(text) and text[end] == text[start]:
            end += 1
        length = end - start
        if length >= 3:
            runs.append({"start": start, "length": length})
        start = end
    return runs


def _sequences(text: str) -> list[dict]:
    found: list[dict] = []
    seen: set[tuple] = set()
    for alphabet, kind in _SEQUENCE_ALPHABETS:
        for direction in (1, -1):
            i = 0
            while i < len(text):
                j = i
                while j + 1 < len(text):
                    a = alphabet.find(text[j])
                    b = alphabet.find(text[j + 1])
                    if a < 0 or b < 0 or b != a + direction:
                        break
                    j += 1
                length = j - i + 1
                if length >= 4:
                    key = (i, length, kind, direction)
                    if key not in seen:
                        seen.add(key)
                        found.append({
                            "start": i,
                            "length": length,
                            "kind": kind,
                            "direction": "ascending" if direction == 1 else "descending",
                        })
                    i = j + 1
                else:
                    i += 1
    found.sort(key=lambda item: (item["start"], -item["length"]))
    return found


def _year_positions(text: str) -> list[int]:
    return [match.start() for match in _YEAR_RE.finditer(text)]


def _base_score(entropy_bits: float) -> int:
    if entropy_bits < BAND_1:
        return 0
    if entropy_bits < BAND_2:
        return 1
    if entropy_bits < BAND_3:
        return 2
    if entropy_bits < BAND_4:
        return 3
    return 4


def _finite_exp2(log2_value: float) -> float | None:
    if log2_value > math.log2(sys.float_info.max):
        return None
    return math.exp(log2_value * math.log(2.0))


def _readable_duration(seconds: float | None) -> tuple[str, str]:
    if seconds is None:
        return (
            "估算值超过双精度浮点可表示范围（理论上不可行，实际无需等待）",
            "Estimate exceeds the float range (theoretically infeasible in practice)",
        )
    if seconds < 1:
        return "不足 1 秒", "less than 1 second"
    year_seconds = 365.25 * 86400
    units = (
        (year_seconds, "年", "years"),
        (86400.0, "天", "days"),
        (3600.0, "小时", "hours"),
        (60.0, "分钟", "minutes"),
    )
    for size, zh_unit, en_unit in units:
        if seconds >= size:
            value = seconds / size
            text = f"{value:.2e}" if value >= 1_000_000 else f"{value:.1f}"
            return f"约 {text} {zh_unit}", f"about {text} {en_unit}"
    return f"约 {seconds:.1f} 秒", f"about {seconds:.1f} seconds"


def _guess_scenario(entropy_bits: float, rate: int, code: str, zh_name: str,
                    en_name: str) -> dict:
    # 平均猜测次数 = 2^(H-1)；log2 形式先算，避免大熵值直接溢出。
    log2_guesses = max(0.0, entropy_bits - 1.0)
    log2_seconds = log2_guesses - math.log2(rate)
    average_guesses = _finite_exp2(log2_guesses)
    crack_seconds = _finite_exp2(log2_seconds)
    zh_readable, en_readable = _readable_duration(crack_seconds)
    return {
        "code": code,
        "name_zh": zh_name,
        "name_en": en_name,
        "rate_per_second": rate,
        "average_guesses": average_guesses,
        "average_guesses_log2": round(log2_guesses, 4),
        "crack_seconds": crack_seconds,
        "crack_seconds_log2": round(log2_seconds, 4),
        "estimated": True,
        "readable": bi("duration_estimate", zh_readable, en_readable),
    }


def _build_rules(password: str, lower: str, common: bool, direct_common: bool,
                 leet_common: bool) -> list[dict]:
    rules: list[dict] = []

    if direct_common:
        rules.append(bi(
            "common_password",
            "密码命中内置常见弱口令词表（小写化后完全匹配）。",
            "Password matches the built-in common-password list (exact lowercased match).",
            list_size=len(COMMON_PASSWORDS),
        ))
    elif leet_common:
        rules.append(bi(
            "common_substitution",
            "密码经常见字符替换（如 @→a、4→a、3→e、1→i、0→o、$→s）归一化后命中常见弱口令。",
            "Password matches a common password after leet normalization "
            "(@→a, 4→a, 3→e, 1→i, 0→o, $→s).",
            normalized_length=len(lower.translate(_LEET_TABLE)),
        ))

    repeated = _repeated_runs(lower)
    if repeated:
        rules.append(bi(
            "repeated_chars",
            "存在长度至少 3 的连续重复字符（三个及以上相同字符相连），模式化程度高。",
            "Contains a run of at least 3 repeated characters (three or more identical characters in a row); highly patterned.",
            max_run_length=max(run["length"] for run in repeated),
            runs=repeated,
        ))

    sequences = _sequences(lower)
    if sequences:
        rules.append(bi(
            "sequence",
            "存在长度至少 4 的连续序列（数字、字母或键盘行，支持正序/倒序）。",
            "Contains a sequence of at least 4 consecutive characters "
            "(digits, letters or keyboard rows; ascending or descending).",
            count=len(sequences),
            sequences=sequences,
        ))

    if password and all(ch in string.digits for ch in password):
        rules.append(bi(
            "pure_digits",
            "密码仅由数字组成，字符池只有 10，且易被字典/规律覆盖。",
            "Password contains digits only; the alphabet size is just 10 and patterns are easy to guess.",
            length=len(password),
        ))

    if password and all(ch in string.ascii_letters for ch in password):
        rules.append(bi(
            "pure_letters",
            "密码仅由英文字母组成，缺少数字与符号，字符池与组合空间受限。",
            "Password contains ASCII letters only; no digits or symbols, limiting the search space.",
            length=len(password),
        ))

    years = _year_positions(password)
    if years:
        rules.append(bi(
            "year",
            "密码包含 1900–2099 范围内的四位年份，常见于生日/纪念日组合，可预测性强。",
            "Password contains a four-digit year between 1900 and 2099, a common predictable pattern.",
            count=len(years),
            positions=years,
        ))

    return rules


def _build_suggestions(password: str, classes: dict, pool_size: int, entropy_bits: float,
                       common: bool, rule_codes: set[str]) -> list[dict]:
    suggestions: list[dict] = []

    def add(item: dict) -> None:
        if not any(existing["code"] == item["code"] for existing in suggestions):
            suggestions.append(item)

    if common:
        add(bi(
            "avoid_common",
            "立即更换为未出现在常见词表中的密码；不要使用任何泄露/弱口令。",
            "Replace it immediately with a password absent from common lists; never reuse a leaked/weak password.",
        ))
    if "repeated_chars" in rule_codes:
        add(bi(
            "avoid_repetition",
            "避免 aaa、1111 这类重复片段，改用彼此不同的字符。",
            "Avoid repeated runs such as aaa or 1111; use distinct characters.",
        ))
    if "sequence" in rule_codes:
        add(bi(
            "avoid_sequences",
            "避免 1234、abcd、qwer 等连续或键盘行序列，可改用随机组合或长口令短语。",
            "Avoid consecutive or keyboard-row sequences such as 1234, abcd or qwer; use random combinations or a passphrase.",
        ))
    if "pure_digits" in rule_codes or "pure_letters" in rule_codes:
        add(bi(
            "avoid_pure_class",
            "混合大小写字母、数字与符号，扩大字符池；不要只使用单一字符类别。",
            "Mix upper/lower-case letters, digits and symbols to enlarge the alphabet; do not use a single character class.",
        ))
    if "year" in rule_codes:
        add(bi(
            "avoid_year",
            "避免生日、年份等可预测信息，尤其不要把年份与简单数字组合。",
            "Avoid birthdays, years and other predictable information, especially years combined with simple digits.",
        ))

    missing = [name for name in ("lower", "upper", "digit", "symbol")
               if not classes[name]["present"]]
    if missing:
        add(bi(
            "add_character_classes",
            "可加入尚未使用的字符类别以扩大字符池（不建议仅靠堆叠符号，长度更重要）。",
            "Consider adding unused character classes to enlarge the alphabet (length matters more than symbol stacking).",
            missing=missing,
        ))

    if len(password) < 12:
        add(bi(
            "increase_length",
            "建议长度至少 12 个字符；长口令短语（4–6 个无关单词）通常比短而复杂的密码更易记且更强。",
            "Use at least 12 characters; a long passphrase of 4–6 unrelated words is often stronger and easier to remember.",
            current_length=len(password),
            recommended_min_length=12,
        ))

    if entropy_bits < BAND_3:
        add(bi(
            "increase_entropy",
            "理论熵偏低：优先增加长度与字符多样性，而不是只替换个别字符（如 a→@）。",
            "Theoretical entropy is low: prioritize length and diversity over isolated substitutions such as a→@.",
            entropy_bits=round(entropy_bits, 2),
            target_bits=60,
        ))

    if not suggestions:
        add(bi(
            "keep_unique",
            "强度良好：请为每个账户使用不同密码，并借助密码管理器生成与保存；定期更换已泄露密码。",
            "Strength looks good: use a unique password per account, generate/store it with a password manager, and rotate leaked passwords.",
        ))

    return suggestions


def _run(*, password: str) -> ToolResult:
    length = len(password)
    stats = _class_stats(password)
    classes = stats["classes"]
    pool_size = stats["pool_size"]
    entropy_bits = length * math.log2(pool_size) if pool_size > 0 else 0.0

    lower = password.lower()
    normalized = lower.translate(_LEET_TABLE)
    direct_common = lower in COMMON_PASSWORDS
    leet_common = (not direct_common) and normalized in COMMON_PASSWORDS
    common = direct_common or leet_common

    rules = _build_rules(password, lower, common, direct_common, leet_common)
    rule_codes = {rule["code"] for rule in rules}

    score = _base_score(entropy_bits)
    if common:
        score = 0
    else:
        penalty_codes = {
            "repeated_chars", "sequence", "common_substitution",
            "pure_digits", "pure_letters", "year",
        }
        penalties = min(MAX_PENALTY, len(rule_codes & penalty_codes))
        score = max(0, score - penalties)

    suggestions = _build_suggestions(
        password, classes, pool_size, entropy_bits, common, rule_codes
    )

    guess_time = {
        "fast_offline": _guess_scenario(
            entropy_bits, RATE_FAST_OFFLINE, "fast_offline",
            "快速离线哈希（1e10 次/秒）", "Fast offline hash (1e10 guesses/s)",
        ),
        "slow_hash": _guess_scenario(
            entropy_bits, RATE_SLOW_HASH, "slow_hash",
            "慢速哈希（1e5 次/秒）", "Slow hash (1e5 guesses/s)",
        ),
    }

    return {
        "ok": True,
        "data": {
            "length": length,
            "classes": classes,
            "pool_size": pool_size,
            "entropy_bits": round(entropy_bits, 6),
            "score": score,
            "common": common,
            "rules": rules,
            "suggestions": suggestions,
            "guess_time": guess_time,
            "estimate_assumptions": bi(
                "estimate_assumptions",
                "平均猜测次数按 2^(熵-1) 估算；速率为假设的离线哈希吞吐，未计入盐、"
                "慢哈希算法、GPU/集群算力、字典与模式攻击；熵为理论上界，不代表真实可破解时间。",
                "Average guesses use 2^(entropy-1); rates are assumed offline hash throughput and "
                "exclude salts, slow KDFs, GPU/cluster power, dictionary and pattern attacks; "
                "entropy is a theoretical upper bound, not a real crack time.",
            ),
        },
    }


SPEC = ToolSpec(
    id="crypto.password_strength",
    group="crypto",
    name_zh="密码强度评估",
    name_en="Password strength estimator",
    params=(_PARAM_PASSWORD,),
    run=_run,
)
