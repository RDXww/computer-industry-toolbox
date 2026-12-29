from ...core import ParamSpec, ToolResult, ToolSpec
from .. import _native


# R0 基准（benchmarks/run_benchmarks.py，2026-12-28 实测）：
# 小输入（约 1–10 KiB）Python 仅毫秒级，sidecar 管道/JSON 开销占比高，
# 故总字符数低于阈值时直接走权威 Python 实现；阈值以上才尝试 native，
# 任何失败静默回退。阈值被 tests/test_native_parity.py 锁定（低于阈值不调桥）。
#
# 仅字符数仍不足以区分工作量：同一行大量重复、只有微小增量的输入会被
# 「共享行集合过滤 + 公共前后缀裁剪」廉价清空，Python 亚毫秒完成，而
# sidecar 有 JSON/IPC 地板（实测 32–128 KiB 前缀主导型反而慢约 3×）。
# 因此再加一道中段 LCS 规模门：裁剪后两侧中段行数乘积达到该值才过桥；
# 混合词表/交错增删型输入中段接近全量，16 KiB 档即可达 7 万 cells 以上。
NATIVE_MIN_TOTAL_CHARS = 16 * 1024
NATIVE_MIN_LCS_CELLS = 20_000
_NATIVE_TOOL_ID = "text.diff"


def _lcs_lengths(old: list[str], new: list[str]) -> list[int]:
    previous = [0] * (len(new) + 1)
    for old_line in old:
        current = [0]
        for column, new_line in enumerate(new):
            if old_line == new_line:
                current.append(previous[column] + 1)
            else:
                current.append(max(previous[column + 1], current[-1]))
        previous = current
    return previous


def _split_column(old: list[str], new: list[str], middle: int) -> int:
    forward = _lcs_lengths(old[:middle], new)
    backward = _lcs_lengths(old[middle:][::-1], new[::-1])
    return max(
        range(len(new) + 1),
        key=lambda column: forward[column] + backward[len(new) - column],
    )


def _lcs(old: list[str], new: list[str]) -> list[str]:
    if len(new) > len(old):
        old, new = new, old
    if not new:
        return []
    if len(new) == 1:
        return new if new[0] in old else []

    start = 0
    while start < len(new) and old[start] == new[start]:
        start += 1
    old_end, new_end = len(old), len(new)
    while start < new_end and old[old_end - 1] == new[new_end - 1]:
        old_end -= 1
        new_end -= 1
    if start or new_end < len(new):
        return old[:start] + _lcs(old[start:old_end], new[start:new_end]) + old[old_end:]

    middle = len(old) // 2
    column = _split_column(old, new, middle)
    return _lcs(old[:middle], new[:column]) + _lcs(old[middle:], new[column:])


def _prepare(old: str, new: str):
    """splitlines + 共享行集合过滤；Python 权威实现与路由规模门共用。"""
    before = old.splitlines()
    after = new.splitlines()
    shared = set(before).intersection(after)
    common_old = [line for line in before if line in shared]
    common_new = [line for line in after if line in shared]
    return before, after, common_old, common_new


def _middle_cells(common_old: list[str], common_new: list[str]) -> int:
    """镜像 :func:`_lcs` 入口的长度交换与公共前缀/后缀裁剪，返回中段行数乘积。

    乘积为 0 表示首轮裁剪即可清空问题（Python 走廉价路径），不应为其支付
    sidecar 的 JSON/IPC 地板开销；该值只用于路由，不参与结果计算。
    """
    if len(common_new) > len(common_old):
        common_old, common_new = common_new, common_old
    old_len, new_len = len(common_old), len(common_new)

    start = 0
    while start < new_len and common_old[start] == common_new[start]:
        start += 1
    old_end, new_end = old_len, new_len
    while start < new_end and common_old[old_end - 1] == common_new[new_end - 1]:
        old_end -= 1
        new_end -= 1
    return (old_end - start) * (new_end - start)


def _build_changes(before: list[str], after: list[str], common: list[str]) -> ToolResult:
    changes = []
    old_start = new_start = 0
    for line in common:
        old_end = before.index(line, old_start)
        new_end = after.index(line, new_start)
        changes.extend({"op": "deleted", "text": item} for item in before[old_start:old_end])
        changes.extend({"op": "added", "text": item} for item in after[new_start:new_end])
        changes.append({"op": "unchanged", "text": line})
        old_start = old_end + 1
        new_start = new_end + 1
    changes.extend({"op": "deleted", "text": item} for item in before[old_start:])
    changes.extend({"op": "added", "text": item} for item in after[new_start:])
    return {"ok": True, "data": changes}


def _run_python(*, old: str, new: str) -> ToolResult:
    before, after, common_old, common_new = _prepare(old, new)
    common = _lcs(common_old, common_new)
    return _build_changes(before, after, common)


def _run(*, old: str, new: str) -> ToolResult:
    # 双门路由：总字符数（避免小输入）+ 中段 LCS 规模（避免廉价重复输入）。
    # 门未过、sidecar 不可用或任何协议/业务异常，都静默回退权威 Python 实现。
    if len(old) + len(new) >= NATIVE_MIN_TOTAL_CHARS and _native.is_enabled():
        before, after, common_old, common_new = _prepare(old, new)
        if _middle_cells(common_old, common_new) >= NATIVE_MIN_LCS_CELLS:
            response = _native.call(_NATIVE_TOOL_ID, {"old": old, "new": new})
            if response is not None and response.get("ok") is True:
                # data 与 Python 结果同构（list[dict]）；协议级/业务级异常一律回退。
                return {"ok": True, "data": response["data"]}
        # 门未过或调用失败：复用已完成的预处理，直接走权威实现，不重复 split/过滤。
        common = _lcs(common_old, common_new)
        return _build_changes(before, after, common)
    return _run_python(old=old, new=new)


SPEC = ToolSpec(
    id="text.diff",
    group="text",
    name_zh="文本逐行对比",
    name_en="Line-by-line text diff",
    params=(
        ParamSpec("old", "text", required=False, default="", label_zh="原文本", label_en="Original text"),
        ParamSpec("new", "text", required=False, default="", label_zh="新文本", label_en="New text"),
    ),
    run=_run,
)
