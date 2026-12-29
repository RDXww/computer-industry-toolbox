import re
from collections import Counter

from ...core import ParamSpec, ToolResult, ToolSpec
from .. import _native
from ._shared import TEXT_PARAM, words


# 与 text.stats / text.diff 同一套门控哲学：按原始 text 的 Unicode 码点长度
# （len(text)，非字节、非分词后长度）门控；阈值以上才尝试桥接，任何异常/超时/
# 协议不符/业务错误都静默回退下面的权威 Python 实现。阈值被
# tests/test_native_parity.py 锁定（16383/16384/16385 码点上下沿）。
NATIVE_MIN_CHARS = 16 * 1024
_NATIVE_TOOL_ID = "text.frequency"
# text.frequency 没有业务错误分支（参数由绑定层校验），错误码白名单为空。
_NATIVE_ERROR_CODES = frozenset()

# Unicode lower 兼容性保守能力门控（2026-12-28 全码点 spike，详见
# audit/evening-rust-benchmark.md §4 与 tests/test_native_parity.py）：
#
# 用本机 py -3（Python 3.13.0 与 PATH python 3.13.16 均为 Unicode 15.1.0）
# 枚举全部码点的 str.lower()，再与 rustc 1.101.0（gnu，Rust 自带更新版
# Unicode 表）char::to_lowercase() 逐码点对比：
# - Python 的 1433 个非恒等 lower 映射在 Rust 侧全部逐码点一致，唯一的
#   一码点→多码点展开 U+0130 İ → U+0069 U+0307（i + 组合点）也一致；
#   ß(U+00DF)/ﬁ(U+FB01) 的 str.lower() 本身恒等（展开成 ss/fi 的是
#   casefold()，不是 lower()）。
# - 唯一差异方向：Rust 新版 Unicode 多出 75 个「Python 3.13 视为未分配、
#   lower 恒等，而 Rust 给出小写映射」的码点，压缩为下面 27 个闭区间。
# - 这些码点全部是非汉字、非 ASCII 字符；按 _shared.words 的分词+汉字过滤，
#   它们在 lower 之前就被丢弃，不可能进入 Counter 键（spike 已验证
#   「保留的非 ASCII 字符集 == 汉字名前缀集合（98,682 字）」且该集合与
#   Python lower 非恒等映射集交集为空）。
#
# 尽管如此，按「正确性优先、严禁输出与 Python 不同的大小写结果而不回退」
# 的要求，这里仍保留一道可审计的保守门控：原始 text 只要命中任一差异码点
# （无论是否会被分词器丢弃），就不桥接、直接走权威 Python。门控用编译期
# 字符类正则在 C 层扫描，避免对大文本引入 Python 逐字符循环开销。
# 若将来 Rust 升级 Unicode 版本导致差异集扩大，应重新跑 spike 扩充本表；
# 未收录的差异码点在当前分词口径下也无法进入计数（见上），但保守起见应同步更新。
_NATIVE_LOWER_RISK_RANGES = (
    (0x1C89, 0x1C89),
    (0xA7CB, 0xA7CC),
    (0xA7CE, 0xA7CE),
    (0xA7D2, 0xA7D2),
    (0xA7D4, 0xA7D4),
    (0xA7DA, 0xA7DA),
    (0xA7DC, 0xA7DD),
    (0xA7E2, 0xA7E2),
    (0xAB6C, 0xAB6D),
    (0x10D50, 0x10D65),
    (0x16EA0, 0x16EB8),
    (0x1DF40, 0x1DF40),
    (0x1DF48, 0x1DF48),
    (0x1DF4A, 0x1DF4A),
    (0x1DF4D, 0x1DF4D),
    (0x1DF51, 0x1DF51),
    (0x1DF68, 0x1DF68),
    (0x1DF6A, 0x1DF6A),
    (0x1DF6C, 0x1DF6C),
    (0x1DF6E, 0x1DF6E),
    (0x1DF72, 0x1DF72),
    (0x1DF74, 0x1DF74),
    (0x1DF76, 0x1DF76),
    (0x1DF78, 0x1DF78),
    (0x1DF7A, 0x1DF7A),
    (0x1DF7C, 0x1DF7C),
    (0x1DF7E, 0x1DF7E),
)


def _build_lower_risk_regex(ranges: tuple[tuple[int, int], ...]) -> re.Pattern[str]:
    parts: list[str] = []
    for low, high in ranges:
        if low == high:
            parts.append(rf"\U{low:08X}")
        else:
            parts.append(rf"\U{low:08X}-\U{high:08X}")
    return re.compile("[" + "".join(parts) + "]")


_LOWER_RISK_RE = _build_lower_risk_regex(_NATIVE_LOWER_RISK_RANGES)


def _lower_capable(text: str) -> bool:
    """文本是否不含任何 Rust/Python lower 映射可能不一致的码点。

    仅在 ``case_sensitive=False``（确实会执行 lower）时需要调用；返回 False
    表示应跳过 native 桥接，直接使用权威 Python 实现。
    """
    return _LOWER_RISK_RE.search(text) is None


def _run_python(*, text: str, case_sensitive: bool) -> ToolResult:
    counts = Counter(word if case_sensitive else word.lower() for word in words(text))
    return {"ok": True, "data": dict(counts.most_common())}


def _run(*, text: str, case_sensitive: bool) -> ToolResult:
    # 长度门控 + 原生开关；区分大小写时不做 lower，无需小写能力门控。
    # 任一条件不满足、桥接异常或响应协议不符，都静默回退权威 Python。
    if len(text) >= NATIVE_MIN_CHARS and _native.is_enabled():
        if case_sensitive or _lower_capable(text):
            try:
                response = _native.call(
                    _NATIVE_TOOL_ID,
                    {"text": text, "case_sensitive": bool(case_sensitive)},
                )
            except Exception:
                # 孤立代理等场景可能在桥接编码期抛 UnicodeEncodeError，工具层兜底。
                response = None
            if response is not None and response.get("ok") is True:
                # data 是按 most_common 顺序排列的 {词: 计数} 对象。
                return {"ok": True, "data": response["data"]}
    return _run_python(text=text, case_sensitive=case_sensitive)


SPEC = ToolSpec(
    id="text.frequency",
    group="text",
    name_zh="词频统计（汉字与英文单词）",
    name_en="Word frequency (Chinese characters and English words)",
    params=(
        TEXT_PARAM,
        ParamSpec(
            "case_sensitive", "bool", required=False, default=False,
            label_zh="区分英文大小写", label_en="Case-sensitive English words",
        ),
    ),
    run=_run,
)
