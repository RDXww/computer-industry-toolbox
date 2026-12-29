from ...core import ToolResult, ToolSpec
from .. import _native
from ._shared import TEXT_PARAM, words


# 与 text.diff 同一套门控哲学（docs/RUST_PLAN.md §12 晚间基准初值 16384 码点）：
# 小输入下 sidecar 的 JSON/IPC 地板高于 Python 纯标准库扫描，故按原始 text 的
# Unicode 码点长度（len(text)，非字节、非分词后长度）门控；阈值以上才尝试桥接，
# 任何异常/超时/协议不符/业务错误都静默回退下面的权威 Python 实现。
# 阈值被 tests/test_native_parity.py 锁定（16383/16384/16385 码点上下沿）。
NATIVE_MIN_CHARS = 16 * 1024
_NATIVE_TOOL_ID = "text.stats"
# text.stats 没有业务错误分支（参数由绑定层校验），错误码白名单为空；
# 即使 sidecar 返回 ok:false 也一律回退权威 Python，与 text.diff 模式一致。
_NATIVE_ERROR_CODES = frozenset()


def _run_python(*, text: str) -> ToolResult:
    lines = text.splitlines()
    chinese_characters = english_characters = english_words = 0
    chinese_lines = english_lines = 0
    for line in lines:
        has_chinese = has_english = False
        for word in words(line):
            if word[0].isascii():
                has_english = True
                english_characters += sum(char.isalpha() for char in word)
                english_words += 1
            else:
                has_chinese = True
                chinese_characters += 1
        chinese_lines += has_chinese
        english_lines += has_english

    data = {
        "characters": len(text),
        "words": chinese_characters + english_words,
        "lines": len(lines),
        "chinese_characters": chinese_characters,
        "chinese_words": chinese_characters,
        "chinese_lines": chinese_lines,
        "english_characters": english_characters,
        "english_words": english_words,
        "english_lines": english_lines,
    }
    return {"ok": True, "data": data}


def _run(*, text: str) -> ToolResult:
    if len(text) >= NATIVE_MIN_CHARS and _native.is_enabled():
        try:
            response = _native.call(_NATIVE_TOOL_ID, {"text": text})
        except Exception:
            # 例如孤立代理在 payload.encode("utf-8") 阶段抛 UnicodeEncodeError；
            # 桥接层约定失败返回 None，但编码期异常需要在工具层兜底，绝不向用户抛错。
            response = None
        if response is not None and response.get("ok") is True:
            # data 与 Python 结果同构（固定 9 键对象）；协议/业务异常一律回退。
            return {"ok": True, "data": response["data"]}
    return _run_python(text=text)


SPEC = ToolSpec(
    id="text.stats",
    group="text",
    name_zh="中英文字符、词和行统计",
    name_en="Chinese and English character, word and line counts",
    params=(TEXT_PARAM,),
    run=_run,
)
