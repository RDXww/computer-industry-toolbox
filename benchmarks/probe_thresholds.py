"""阈值拐点探针（R0 基准的补充，可复跑）。

正式基准 benchmarks/run_benchmarks.py 只给三档；本脚本在候选阈值附近加密扫描：
- text.diff：总字符 4/8/16/32 KiB 附近，Python vs native（native 强制阈值 0）；
- stack_vm：step_limit 10k/50k/100k/200k 的满负荷倒计时循环，以及
  「高 cap 但实际 45 步」的默认 cap 代理场景（衡量 IPC 地板开销）。

输出 benchmarks/results/threshold-probe-py<tag>.{json,md}。
不进 tests discover（benchmarks/ 目录）。
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_benchmarks as rb  # noqa: E402
from toolbox.tools import _native  # noqa: E402
from toolbox.tools.text import diff as diff_mod  # noqa: E402
from toolbox.tools.interpreter import stack_vm as vm_mod  # noqa: E402

RESULTS_DIR = ROOT / "benchmarks" / "results"

# 生产阈值在 paired_measure 强制置 0 前先留存，用于判定「按现网阈值是否路由」。
PROD_CHAR_THRESHOLD = diff_mod.NATIVE_MIN_TOTAL_CHARS
PROD_CELL_THRESHOLD = diff_mod.NATIVE_MIN_LCS_CELLS


def _diff_shape_stats(old: str, new: str) -> dict:
    before, after, common_old, common_new = diff_mod._prepare(old, new)  # noqa: SLF001
    cells = diff_mod._middle_cells(common_old, common_new)  # noqa: SLF001
    return {
        "total_chars": len(old) + len(new),
        "lines_before": len(before),
        "lines_after": len(after),
        "common_old_lines": len(common_old),
        "common_new_lines": len(common_new),
        "middle_cells": cells,
        "routed_by_production_gate": (
            len(old) + len(new) >= PROD_CHAR_THRESHOLD and cells >= PROD_CELL_THRESHOLD
        ),
    }


def paired_measure(registry, tool, params, reps=7, warmup=2):
    """同一参数分别测 Python 权威与 native 强制过桥，返回中位/最小 ms。"""
    diff_mod.NATIVE_MIN_TOTAL_CHARS = 0
    diff_mod.NATIVE_MIN_LCS_CELLS = 0
    vm_mod.NATIVE_MIN_STEPS = 0
    vm_mod.NATIVE_MIN_PROGRAM_CHARS = 0

    _native.disable("probe-python")
    py = rb.measure(lambda: registry.run(tool, params), warmup, reps)
    py_result = py.pop("last_result")

    _native.reset_for_tests()
    _native.enable()
    nat = rb.measure(lambda: registry.run(tool, params), warmup, reps)
    nat_result = nat.pop("last_result")
    _native.shutdown()

    equal = py_result == nat_result
    return {
        "python_median_ms": py["median_ms"],
        "python_min_ms": py["min_ms"],
        "native_median_ms": nat["median_ms"],
        "native_min_ms": nat["min_ms"],
        "speedup": round(py["median_ms"] / nat["median_ms"], 2) if nat["median_ms"] else None,
        "delta_ms": round(nat["median_ms"] - py["median_ms"], 3),
        "parity_equal": equal,
        "py_ok": py_result.get("ok"),
        "nat_ok": nat_result.get("ok"),
    }


def main():
    registry = rb.build_registry()
    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "machine": rb.toolchain_info(),
        "binary": rb.binary_info(),
        "diff": [],
        "diff_shapes": [],
        "vm": [],
        "vm_cap_proxy": [],
    }

    # ---- diff：按目标总字符反推行数（每行 old+new 约 60 字节，随池内容浮动）----
    for target_kib in (4, 8, 16, 32):
        n_lines = max(20, int(target_kib * 1024 / 60))
        old, new = rb.make_diff_input(n_lines, 32)
        total_chars = len(old) + len(new)
        row = {
            "target_kib": target_kib,
            "n_lines_per_text": n_lines,
            "total_chars": total_chars,
            "total_bytes": len(old.encode()) + len(new.encode()),
        }
        row.update(_diff_shape_stats(old, new))
        row.update(paired_measure(registry, "text.diff", {"old": old, "new": new}))
        report["diff"].append(row)
        print(f"[diff] ~{target_kib}KiB actual={row['total_bytes']}B cells={row['middle_cells']} "
              f"py={row['python_median_ms']}ms nat={row['native_median_ms']}ms "
              f"x{row['speedup']} equal={row['parity_equal']}", flush=True)

    # ---- diff 结构门：字符数相同但 LCS 工作量不同的三类形态 ----
    # 1) 前缀主导：同一行重复上千次，仅尾部微小增量（Python 前后缀裁剪后中段为空）；
    # 2) 混合词表：32 词表随机行 + 15% 增删改（中段接近全量，真 LCS 重算）；
    # 3) 长前缀 + 混合尾部：70% 完全相同前缀，后 30% 为混合增删改。
    repeat_line = "重复行内容 alpha beta gamma delta\n"

    def prefix_heavy(n_full: int) -> tuple[str, str]:
        return repeat_line * n_full, repeat_line * (n_full - 20) + "新增的一行\n"

    def prefix_tail(n_prefix: int, n_tail: int) -> tuple[str, str]:
        prefix = ["公共前缀行-0000-相同内容"] * n_prefix
        tail_old, tail_new = rb.make_diff_input(n_tail, 32)
        old = "\n".join(prefix + tail_old.splitlines())
        new = "\n".join(prefix + tail_new.splitlines())
        return old, new

    shapes = [
        ("prefix_heavy_32K", *prefix_heavy(560)),
        ("prefix_heavy_128K", *prefix_heavy(2240)),
        ("mixed_pool_16K", *rb.make_diff_input(273, 32)),
        ("mixed_pool_32K", *rb.make_diff_input(546, 32)),
        ("long_prefix_tail_32K", *prefix_tail(784, 336)),
    ]
    for name, old, new in shapes:
        row = {"shape": name}
        row.update(_diff_shape_stats(old, new))
        row.update(paired_measure(registry, "text.diff", {"old": old, "new": new}))
        report["diff_shapes"].append(row)
        print(f"[diff-shape] {name}: chars={row['total_chars']} cells={row['middle_cells']} "
              f"route={row['routed_by_production_gate']} py={row['python_median_ms']}ms "
              f"nat={row['native_median_ms']}ms x{row['speedup']} equal={row['parity_equal']}",
              flush=True)

    # ---- vm：满负荷倒计时，cap 即扫描阈值（实际步数 5n+2 <= cap）----
    for cap in (10_000, 50_000, 100_000, 200_000):
        n = (cap - 2) // 5
        program = rb.make_vm_countdown(n)
        actual_steps = 5 * n + 2
        row = {"step_limit": cap, "actual_steps": actual_steps, "program_bytes": len(program)}
        row.update(paired_measure(
            registry, "interpreter.stack_vm",
            {"program": program, "step_limit": cap},
        ))
        report["vm"].append(row)
        print(f"[vm] cap={cap} steps={actual_steps} "
              f"py={row['python_median_ms']}ms nat={row['native_median_ms']}ms "
              f"x{row['speedup']} equal={row['parity_equal']}", flush=True)

    # ---- vm cap 代理：高 cap（默认 100000）但程序 45 步即 halt ----
    fixture = rb.FIXTURE_VM.read_text(encoding="utf-8")
    for cap in (100_000,):
        row = {"step_limit": cap, "actual_steps": 45, "program_bytes": len(fixture)}
        row.update(paired_measure(
            registry, "interpreter.stack_vm",
            {"program": fixture, "step_limit": cap},
        ))
        report["vm_cap_proxy"].append(row)
        print(f"[vm-proxy] cap={cap} actual=45 "
              f"py={row['python_median_ms']}ms nat={row['native_median_ms']}ms "
              f"delta={row['delta_ms']}ms equal={row['parity_equal']}", flush=True)

    tag = f"py{sys.version_info.major}{sys.version_info.minor}{sys.version_info.micro}"
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = RESULTS_DIR / f"threshold-probe-{tag}.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    md = ["# 阈值拐点探针（benchmarks/probe_thresholds.py 自动生成）\n",
          f"- 生成时间：{report['generated_at']}",
          f"- Python：{report['machine']['python_version']}",
          f"- sidecar：{report['binary'].get('version')}\n",
          f"- 生产路由双门：总字符 ≥ {PROD_CHAR_THRESHOLD} 且中段 cells ≥ {PROD_CELL_THRESHOLD}\n",
          "## text.diff（总字符扫描，native 强制过桥）\n",
          "| 目标 | 实际字节 | 中段 cells | Python ms | native ms | 加速比 | native-Python ms | parity |",
          "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for r in report["diff"]:
        md.append(f"| {r['target_kib']} KiB | {r['total_bytes']} | {r['middle_cells']} | "
                  f"{r['python_median_ms']} | {r['native_median_ms']} | {r['speedup']}× | "
                  f"{r['delta_ms']} | {'PASS' if r['parity_equal'] else 'FAIL'} |")

    md += ["", "## text.diff 结构门形态矩阵（字符数相近、LCS 工作量不同）\n",
           "| 形态 | 总字符 | 共享过滤后 old/new 行 | 中段 cells | 生产门路由 | Python ms | native ms | 加速比 | parity |",
           "| --- | ---: | ---: | ---: | :---: | ---: | ---: | ---: | --- |"]
    for r in report["diff_shapes"]:
        md.append(
            f"| {r['shape']} | {r['total_chars']} | {r['common_old_lines']}/{r['common_new_lines']} | "
            f"{r['middle_cells']} | {'是' if r['routed_by_production_gate'] else '否（Python）'} | "
            f"{r['python_median_ms']} | {r['native_median_ms']} | {r['speedup']}× | "
            f"{'PASS' if r['parity_equal'] else 'FAIL'} |"
        )
    md += ["", "## stack_vm（满负荷循环，step_limit=cap）\n",
           "| cap | 实际步数 | Python ms | native ms | 加速比 | native-Python ms | parity |",
           "| ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for r in report["vm"]:
        md.append(f"| {r['step_limit']} | {r['actual_steps']} | {r['python_median_ms']} | "
                  f"{r['native_median_ms']} | {r['speedup']}× | {r['delta_ms']} | "
                  f"{'PASS' if r['parity_equal'] else 'FAIL'} |")
    md += ["", "## 高 cap 小工作量代理（cap=100000，实际 45 步）\n",
           "| cap | 实际步数 | Python ms | native ms | 差值 ms | parity |",
           "| ---: | ---: | ---: | ---: | ---: | --- |"]
    for r in report["vm_cap_proxy"]:
        md.append(f"| {r['step_limit']} | {r['actual_steps']} | {r['python_median_ms']} | "
                  f"{r['native_median_ms']} | {r['delta_ms']} | "
                  f"{'PASS' if r['parity_equal'] else 'FAIL'} |")
    md.append("")
    md_path = RESULTS_DIR / f"threshold-probe-{tag}.md"
    md_path.write_text("\n".join(md), encoding="utf-8")
    print(f"[probe] wrote {json_path}")
    print(f"[probe] wrote {md_path}")

    if any(not r["parity_equal"] for r in
           report["diff"] + report["diff_shapes"] + report["vm"] + report["vm_cap_proxy"]):
        sys.exit(2)


if __name__ == "__main__":
    main()
