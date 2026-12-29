"""R0 真实基准：text.diff 与 interpreter.stack_vm 的纯 Python vs Rust sidecar。

用法（项目根，PowerShell）：

    py -3 -B benchmarks/run_benchmarks.py --backend all
    python -B benchmarks/run_benchmarks.py --backend python

设计约束（见 RUST_BRIEF.md §1）：
- 确定性输入（random.Random(20261227)），大输入现生成、不落盘；
- 每档预热 1 次、计时 5 次（--reps 可调），报告中位数/最小值；
- 纯 Python 列通过 ``_native.disable()`` 走权威实现；native 列强制把试点
  阈值置 0，使小输入也经过 sidecar，以暴露进程/管道负向开销；
- 同时做 Python/native 完整返回 dict 相等校验（基准即 parity 冒烟）；
- 输出 benchmarks/results/benchmark-<python-tag>.{json,md}，不进 tests discover。
"""

from __future__ import annotations

import argparse
import json
import platform
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from toolbox.tools import build_registry  # noqa: E402
from toolbox.tools import _native  # noqa: E402
from toolbox.tools.text import diff as diff_mod  # noqa: E402
from toolbox.tools.interpreter import stack_vm as vm_mod  # noqa: E402

SEED = 20261227
RESULTS_DIR = ROOT / "benchmarks" / "results"
FIXTURE_VM = ROOT / "tests" / "fixtures" / "print_1_to_5.asm"


# ---------------------------------------------------------------------------
# 确定性输入生成
# ---------------------------------------------------------------------------

def make_diff_input(n_lines: int, pool_size: int, mutate: float = 0.15, cjk: bool = True):
    """大量重复行 + 插入/删除/替换的双文本；返回 (old, new)。"""
    rng = random.Random(SEED + n_lines)
    pool = []
    for i in range(pool_size):
        tail = "中文重复行片段" if cjk and i % 3 == 0 else "alpha-beta-gamma-delta"
        pool.append(f"line-{i:04d}-{tail}")
    old = [rng.choice(pool) for _ in range(n_lines)]
    new = list(old)
    for _ in range(int(n_lines * mutate)):
        op = rng.random()
        if op < 0.4 and new:
            new.pop(rng.randrange(len(new)))
        elif op < 0.7:
            new.insert(rng.randrange(len(new) + 1), rng.choice(pool))
        elif new:
            new[rng.randrange(len(new))] = rng.choice(pool)
    return "\n".join(old), "\n".join(new)


def make_vm_countdown(n: int) -> str:
    """递减计数器：每轮 push1/sub/dup/jz/jmp 共 5 步（末轮 jz 跳转无 jmp，4 步），
    末尾 pop/halt 共 2 步。

    实际步数 = 5*n + 2（n 轮非零 + 末轮零值 4 步 + pop/halt 2 步）；
    实测 n=200000 → 1,000,002，n=1,900,000 → 9,500,002。
    """
    return (
        f"push {n}\n"
        "loop:\n"
        "push 1\n"
        "sub\n"
        "dup\n"
        "jz done\n"
        "jmp loop\n"
        "done:\n"
        "pop\n"
        "halt\n"
    )


def diff_tiers():
    # (tier, n_lines, pool)；档位目标约 小<4KiB / 中≈64KiB / 大≈1MiB
    return [
        ("small_1KB", 90, 16),
        ("medium_64KB", 1200, 64),
        ("large_1MB", 19000, 64),
    ]


def vm_tiers():
    fixture = FIXTURE_VM.read_text(encoding="utf-8")
    return [
        ("small_45steps", fixture, 100_000),
        ("medium_1Msteps", make_vm_countdown(200_000), 10_000_000),
        ("large_9p5Msteps", make_vm_countdown(1_900_000), 10_000_000),
    ]


# ---------------------------------------------------------------------------
# 测量
# ---------------------------------------------------------------------------

def measure(fn, warmup: int, reps: int):
    last = None
    for _ in range(warmup):
        last = fn()
    samples = []
    for _ in range(reps):
        start = time.perf_counter()
        last = fn()
        samples.append((time.perf_counter() - start) * 1000.0)
    return {
        "median_ms": round(statistics.median(samples), 3),
        "min_ms": round(min(samples), 3),
        "max_ms": round(max(samples), 3),
        "samples_ms": [round(x, 3) for x in samples],
        "last_result": last,
    }


def toolchain_info():
    info = {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
    }
    for tool in ("rustc", "cargo"):
        try:
            out = subprocess.run([tool, "--version"], capture_output=True, text=True, timeout=15)
            info[tool] = out.stdout.strip() or out.stderr.strip()
        except (OSError, subprocess.SubprocessError) as exc:
            info[tool] = f"unavailable: {exc.__class__.__name__}"
    try:
        out = subprocess.run(["rustc", "-vV"], capture_output=True, text=True, timeout=15)
        for line in out.stdout.splitlines():
            if line.startswith("host:"):
                info["rustc_host"] = line.split(":", 1)[1].strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return info


def binary_info():
    path = _native.find_binary()
    if path is None:
        return {"found": False}
    info = {"found": True, "path": str(path), "bytes": path.stat().st_size}
    version = _native.version()
    info["version"] = version
    return info


def run_tool_suite(registry, backend: str, reps: int, warmup: int, force_native: bool):
    rows = []
    if backend == "native":
        # 基准测量 native 通道时强制所有档位过桥（含小输入负向开销与结构门）。
        diff_mod.NATIVE_MIN_TOTAL_CHARS = 0
        diff_mod.NATIVE_MIN_LCS_CELLS = 0
        vm_mod.NATIVE_MIN_STEPS = 0
        vm_mod.NATIVE_MIN_PROGRAM_CHARS = 0
    else:
        diff_mod.NATIVE_MIN_TOTAL_CHARS = 16 * 1024
        diff_mod.NATIVE_MIN_LCS_CELLS = 20_000
        vm_mod.NATIVE_MIN_STEPS = 100_000
        vm_mod.NATIVE_MIN_PROGRAM_CHARS = 16 * 1024

    # ---- text.diff ----
    for tier, n_lines, pool in diff_tiers():
        old, new = make_diff_input(n_lines, pool)
        input_bytes = len(old.encode("utf-8")) + len(new.encode("utf-8"))
        params = {"old": old, "new": new}
        measured = measure(lambda: registry.run("text.diff", params), warmup, reps)
        result = measured.pop("last_result")
        rows.append({
            "tool": "text.diff", "tier": tier, "input_bytes": input_bytes,
            "input_lines": n_lines * 2, "backend": backend, **measured,
            "ok": result.get("ok"), "output_items": len(result.get("data", [])) if result.get("ok") else None,
            "error": result.get("error") if not result.get("ok") else None,
        })

    # ---- stack_vm ----
    for tier, program, step_limit in vm_tiers():
        input_bytes = len(program.encode("utf-8"))
        params = {"program": program, "step_limit": step_limit}
        measured = measure(lambda: registry.run("interpreter.stack_vm", params), warmup, reps)
        result = measured.pop("last_result")
        data = result.get("data") if result.get("ok") else None
        rows.append({
            "tool": "interpreter.stack_vm", "tier": tier, "input_bytes": input_bytes,
            "input_lines": len(program.splitlines()), "backend": backend, **measured,
            "ok": result.get("ok"),
            "output_steps": data.get("steps") if data else None,
            "output_chars": len(data.get("output", "")) if data else None,
            "error": result.get("error") if not result.get("ok") else None,
        })
    return rows


def parity_check(registry, reps: int, warmup: int):
    """native 与权威 Python 完整返回 dict 相等（同进程先后切换桥）。"""
    checks = []
    diff_mod.NATIVE_MIN_TOTAL_CHARS = 0
    diff_mod.NATIVE_MIN_LCS_CELLS = 0
    vm_mod.NATIVE_MIN_STEPS = 0
    vm_mod.NATIVE_MIN_PROGRAM_CHARS = 0

    def run_both(tool, params):
        _native.disable("benchmark-python")
        py_result = registry.run(tool, params)
        _native.reset_for_tests()
        _native.enable()
        native_result = registry.run(tool, params)
        return py_result, native_result

    for tier, n_lines, pool in diff_tiers():
        old, new = make_diff_input(n_lines, pool)
        py_res, nat_res = run_both("text.diff", {"old": old, "new": new})
        checks.append({"tool": "text.diff", "tier": tier, "equal": py_res == nat_res,
                      "python_ok": py_res.get("ok"), "native_ok": nat_res.get("ok")})

    for tier, program, step_limit in vm_tiers():
        py_res, nat_res = run_both(
            "interpreter.stack_vm", {"program": program, "step_limit": step_limit}
        )
        checks.append({"tool": "interpreter.stack_vm", "tier": tier, "equal": py_res == nat_res,
                       "python_ok": py_res.get("ok"), "native_ok": nat_res.get("ok")})
    _native.disable("benchmark-done")
    return checks


def handshake_benchmark(reps: int = 5):
    path = _native.find_binary()
    if path is None:
        return None
    samples = []
    for _ in range(reps):
        start = time.perf_counter()
        _native._run_version_once(path)  # noqa: SLF001 - 基准需要裸握手耗时
        samples.append((time.perf_counter() - start) * 1000.0)
    return {"median_ms": round(statistics.median(samples), 3),
            "min_ms": round(min(samples), 3), "samples_ms": [round(x, 3) for x in samples]}


def to_markdown(report: dict) -> str:
    lines = []
    env = report["machine"]
    lines.append("# R0 基准原始数据（benchmarks/run_benchmarks.py 自动生成）\n")
    lines.append(f"- 生成时间：{report['generated_at']}")
    lines.append(f"- 机器：{env['platform']} / {env['machine']} / {env['processor']}")
    lines.append(f"- Python：{env['python_version']}（{env['python_executable']}）")
    lines.append(f"- rustc：{env.get('rustc')}；cargo：{env.get('cargo')}；host：{env.get('rustc_host')}")
    bi = report.get("binary") or {}
    if bi.get("found"):
        lines.append(f"- sidecar：`{bi['path']}`（{bi['bytes']/1024:.1f} KiB）")
        lines.append(f"- version：`{bi.get('version')}`")
    else:
        lines.append("- sidecar：未构建/未发现（native 列跳过）")
    hs = report.get("handshake")
    if hs:
        lines.append(f"- `--version` 一次性握手：中位数 {hs['median_ms']} ms（min {hs['min_ms']} ms）")
    lines.append("")

    for tool, title in (("text.diff", "text.diff（逐行 LCS，重复行输入）"),
                        ("interpreter.stack_vm", "interpreter.stack_vm（栈式 VM 循环）")):
        lines.append(f"## {title}\n")
        lines.append("| 档位 | 输入规模 | 后端 | 中位 ms | 最小 ms | 最大 ms | 结果 |")
        lines.append("| --- | ---: | --- | ---: | ---: | ---: | --- |")
        for row in report["rows"]:
            if row["tool"] != tool:
                continue
            size = row["input_bytes"]
            if tool == "text.diff":
                size_text = f"{size/1024:.1f} KiB / {row['input_lines']} 行"
                result = f"{row['output_items']} changes" if row["ok"] else f"ERROR {row['error']}"
            else:
                size_text = f"{size} B / {row['input_lines']} 行程序"
                result = f"steps={row['output_steps']}, out={row['output_chars']}B" if row["ok"] else f"ERROR {row['error']}"
            lines.append(
                f"| {row['tier']} | {size_text} | {row['backend']} | "
                f"{row['median_ms']} | {row['min_ms']} | {row['max_ms']} | {result} |"
            )
        lines.append("")

    # 加速比透视（同档位 python/native 配对）
    lines.append("## 加速比透视（Python 中位 / native 中位）\n")
    lines.append("| 工具 | 档位 | Python ms | native ms | 加速比 | 结论 |")
    lines.append("| --- | --- | ---: | ---: | ---: | --- |")
    by_key = {(r["tool"], r["tier"], r["backend"]): r for r in report["rows"]}
    for tool in ("text.diff", "interpreter.stack_vm"):
        for tier in [t[0] for t in (diff_tiers() if tool == "text.diff" else vm_tiers())]:
            py = by_key.get((tool, tier, "python"))
            nat = by_key.get((tool, tier, "native"))
            if not py or not nat:
                lines.append(f"| {tool} | {tier} | {py['median_ms'] if py else '—'} | "
                             f"{nat['median_ms'] if nat else '—'} | — | 缺 native 列 |")
                continue
            ratio = py["median_ms"] / nat["median_ms"] if nat["median_ms"] else float("inf")
            verdict = "native 更快" if ratio > 1.05 else ("负向开销" if ratio < 0.95 else "基本持平")
            lines.append(f"| {tool} | {tier} | {py['median_ms']} | {nat['median_ms']} | "
                         f"{ratio:.2f}× | {verdict} |")
    lines.append("")

    if report.get("parity"):
        lines.append("## 基准内 parity 校验（完整返回 dict 相等）\n")
        for c in report["parity"]:
            lines.append(f"- {c['tool']} / {c['tier']}：{'PASS' if c['equal'] else 'FAIL'} "
                         f"(py_ok={c['python_ok']}, native_ok={c['native_ok']})")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="R0 Rust pilot benchmarks")
    parser.add_argument("--backend", choices=("all", "python", "native"), default="all")
    parser.add_argument("--reps", type=int, default=5)
    parser.add_argument("--warmup", type=int, default=1)
    args = parser.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    tag = f"py{sys.version_info.major}{sys.version_info.minor}{sys.version_info.micro}"
    registry = build_registry()
    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "seed": SEED,
        "reps": args.reps,
        "warmup": args.warmup,
        "machine": toolchain_info(),
        "binary": binary_info(),
        "rows": [],
        "parity": [],
        "handshake": None,
    }

    backends = ["python", "native"] if args.backend == "all" else [args.backend]
    for backend in backends:
        if backend == "native" and not _native.find_binary():
            print("[bench] native binary not found; skipping native backend", file=sys.stderr)
            continue
        if backend == "python":
            _native.disable("benchmark-python")
        else:
            _native.reset_for_tests()
            _native.enable()
        print(f"[bench] backend={backend} ...", flush=True)
        report["rows"].extend(
            run_tool_suite(registry, backend, args.reps, args.warmup, force_native=(backend == "native"))
        )
        if backend == "native":
            report["handshake"] = handshake_benchmark()
            report["parity"] = parity_check(registry, args.reps, args.warmup)

    _native.shutdown()
    json_path = RESULTS_DIR / f"benchmark-{tag}.json"
    md_path = RESULTS_DIR / f"benchmark-{tag}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md = to_markdown(report)
    md_path.write_text(md, encoding="utf-8")
    print(md)
    print(f"\n[bench] wrote {json_path}")
    print(f"[bench] wrote {md_path}")

    # parity 失败以非零码退出，便于编排者/CI 发现
    if report["parity"] and not all(c["equal"] for c in report["parity"]):
        sys.exit(2)


if __name__ == "__main__":
    main()
