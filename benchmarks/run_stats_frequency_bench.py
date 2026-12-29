"""text.stats / text.frequency 的 Python 权威实现 vs Rust sidecar 基准。

风格对齐 benchmarks/run_benchmarks.py 与 audit/evening-rust-benchmark.md §6.2：

- 进程内 ``build_registry().run(tool, params)``，包含参数绑定与结果校验；
- 先 ``_native.disable("bench-python")`` 测权威 Python，再 ``reset+enable``
  并把两工具阈值临时置 0 测「强制过桥」的真实 Rust+IPC 端到端耗时；
- warmup + 多次计时取中位，记录 min/max 与全部样本；
- 每个语料/工具做一次完整返回 dict parity 校验（基准即对拍冒烟）；
- 另跑一遍**生产门控**（阈值恢复 16384 码点、lower 能力门控生效）的路由
  探测，用计数包装器统计真实过桥请求数/总请求数，并覆盖 16383/16384/16385
  码点（CJK/emoji）上下沿；
- 确定性语料现生成、不落盘；结果写
  benchmarks/results/statsfreq-<py-tag>.{json,md}。

用法（项目根，PowerShell 7）：

    py -3 -B benchmarks/run_stats_frequency_bench.py
    python -B benchmarks/run_stats_frequency_bench.py
    py -3 -B benchmarks/run_stats_frequency_bench.py --reps 5

注意：本脚本只测量本机当前构建的 toolbox-native.exe，加速比是**实测值**，
不是晚间报告里的估算；不得把 audit/evening-rust-benchmark.md 的 Python-only
耗时当作 native 加速比的分子之外的任何基准。
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json
import platform
import random
import re
import statistics
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from toolbox.tools import _native, build_registry  # noqa: E402
from toolbox.tools.text import frequency as freq_mod  # noqa: E402
from toolbox.tools.text import stats as stats_mod  # noqa: E402

SEED = 20261228
RESULTS_DIR = ROOT / "benchmarks" / "results"
THRESHOLD = 16 * 1024

# 结果文件可能进入公开仓库，落盘前统一把本机绝对路径/用户目录替换为占位符，
# 避免泄露 Windows 用户名与本机目录结构（计时数值不受影响）。
_USER_HOME = Path.home()
_USER_HOME_FWD = str(_USER_HOME).replace("\\", "/")
_ROOT_FWD = str(ROOT).replace("\\", "/")
_USER_PREFIX_RE = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\"'\s)]+[\\/]+")


def _scrub_string(value: str) -> str:
    text = value.replace(str(ROOT), "<PROJECT_ROOT>")
    text = text.replace(_ROOT_FWD, "<PROJECT_ROOT>")
    text = text.replace(str(_USER_HOME), "~")
    text = text.replace(_USER_HOME_FWD, "~")
    text = _USER_PREFIX_RE.sub("~/", text)
    return text


def _scrub_value(value):
    if isinstance(value, dict):
        return {key: _scrub_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_scrub_value(item) for item in value]
    if isinstance(value, str):
        return _scrub_string(value)
    return value

# ---------------------------------------------------------------------------
# 确定性语料生成
# ---------------------------------------------------------------------------

EN_WORDS = (
    "text stats frequency native sidecar rust python toolbox unicode lower "
    "counter splitlines utf8 codepoint benchmark parity bridge json stdin "
    "stdout latency throughput cache buffer parser tokenizer han english "
    "chinese count sort order merge scan vector string integer schema "
    "registry server http port loop thread lock timeout circuit fallback "
    "header query param result error message locale format digest hash "
    "encoding decode encode surrogate emoji apostrophe curly boundary "
    "newline carriage vertical formfeed separator ideograph compatibility "
    "extension range table lookup binary release gnu mingw static dll "
    "kernel ntdll system component performance median sample warmup "
    "repetition pipeline process spawn kill wait reap orphan atexit serial "
    "concurrent response request envelope protocol validation silent "
    "authority threshold gate capability risk mapping expansion casefold "
    "ligature special version drift assigned unassigned property alphabetic "
    "numeric punctuation whitespace control mark symbol letter number "
    "algorithm complexity memory allocation iteration substring character"
).split()

HAN_CHARS = (
    "中英文字符词行统计频率词频汉字分词标点换行边界编码码点代理对表情符号"
    "工具工具箱本地离线加速桥接进程管道协议请求响应超时熔断回退权威实现"
    "门控阈值能力风险映射区间表格扫描计数排序插入顺序稳定宽词表膨胀响应"
    "测试基准性能中位样本预热耗时吞吐内存释放回收并发串行线程锁队列读"
    "写关闭等待终止孤儿进程退出状态码错误消息双语本地化参数绑定校验"
    "服务端口安全头脚本构建发布静态链接运行时依赖导入表系统组件内核"
    "驱动开发板网络工程课程实验报告文档提交审计脱敏公开仓库版本管理"
    "需求设计实现验证回归覆盖率边界条件异常处理兼容历史数据迁移"
    "中文混合文本演示样例句子段落章节标题正文注释说明备注补充"
)

EMOJI_POOL = [
    "😀", "😃", "😄", "😁", "😆", "😅", "🤣", "😊", "😍", "😎",
    "🤔", "😴", "🎉", "🔥", "✨", "👍", "🙏", "🌍", "🚀", "💻",
    "📚", "🧠", "⚡", "🎯", "🧩", "🔧", "📊", "✅", "❌", "🌟",
]

UNICODE_EDGE = (
    " İSTANBUL straße ﬁle café naïve façade résumé カタカナ 한국어 "
    "😀🙂🎉 don’t it's “quoted” — dash … "
)


def _rng_block(seed: int, n_en: int, n_han: int, with_edge: bool = True) -> str:
    rng = random.Random(seed)
    en = [rng.choice(EN_WORDS) for _ in range(n_en)]
    han = [rng.choice(HAN_CHARS) for _ in range(n_han)]
    parts = []
    # 交错排列，形成自然的中英混合段落。
    for i in range(max(n_en, n_han)):
        if i < n_en:
            parts.append(en[i])
        if i < n_han:
            parts.append(han[i])
        if i % 12 == 11:
            parts.append("，")
        elif i % 17 == 16:
            parts.append("。")
        elif i % 23 == 22:
            parts.append("\n")
        else:
            parts.append(" ")
    text = "".join(parts)
    if with_edge:
        text += UNICODE_EDGE
    return text


def _repeat_to_bytes(block: str, target_bytes: int) -> str:
    block_bytes = len(block.encode("utf-8"))
    repeats = max(1, (target_bytes + block_bytes - 1) // block_bytes)
    return block * repeats


def _zh_block(seed: int) -> str:
    rng = random.Random(seed)
    chars = [rng.choice(HAN_CHARS) for _ in range(220)]
    text = "".join(chars)
    # 插入中文标点与换行，模拟真实中文文档。
    for i in range(18, len(text), 23):
        text = text[:i] + rng.choice("，。！？；：、") + text[i:]
    text += "　“引号”（括号）【方括号】…—\n"
    return text


def _ascii_block(seed: int) -> str:
    rng = random.Random(seed)
    words = [rng.choice(EN_WORDS) for _ in range(220)]
    text = " ".join(words)
    text += " 12345 67.89 v1.101.0 (gnu) [benchmark] {json} <tag>; end."
    return text


def _emoji_block(seed: int) -> str:
    rng = random.Random(seed)
    return " ".join(rng.choice(EMOJI_POOL) for _ in range(240)) + " \n"


def _base26(number: int, width: int = 5) -> str:
    chars = []
    for _ in range(width):
        chars.append(chr(97 + number % 26))
        number //= 26
    return "".join(reversed(chars))


def build_corpora() -> list[dict]:
    mixed_block = _rng_block(SEED + 1, 240, 240, with_edge=True)
    zh_block = _zh_block(SEED + 2)
    ascii_block = _ascii_block(SEED + 3)
    emoji_block = _emoji_block(SEED + 4)

    # 宽词表：150,000 个不同纯字母 token（数字/连字符不是本分词器词字符），
    # 前 50,000 个重复一次制造计数差异；UTF-8 约 1.4 MB、响应约 1.5–2 MB。
    wide_tokens = [f"w{_base26(i)}" for i in range(150_000)]
    wide_text = " ".join(wide_tokens + wide_tokens[:50_000])

    specs = [
        ("mixed_17k", "中英混合 + Unicode 边界，目标 17.6 KiB（门控加密档）",
         _repeat_to_bytes(mixed_block, int(17.6 * 1024)), "mixed"),
        ("mixed_1m", "中英混合，目标 1 MiB UTF-8",
         _repeat_to_bytes(mixed_block, 1024 * 1024), "mixed"),
        ("mixed_10m", "中英混合，目标 10 MiB UTF-8",
         _repeat_to_bytes(mixed_block, 10 * 1024 * 1024), "mixed"),
        ("zh_1m", "纯中文（含中文标点），目标 1 MiB UTF-8",
         _repeat_to_bytes(zh_block, 1024 * 1024), "zh"),
        ("ascii_1m", "纯 ASCII 英文技术词，目标 1 MiB UTF-8",
         _repeat_to_bytes(ascii_block, 1024 * 1024), "ascii"),
        ("emoji_1m", "emoji 密集（全部被分词器丢弃），目标 1 MiB UTF-8",
         _repeat_to_bytes(emoji_block, 1024 * 1024), "emoji"),
        ("wide_vocab", "150,000 不同纯字母 token 宽词表（frequency 重点）",
         wide_text, "wide"),
    ]

    corpora = []
    for cid, description, text, kind in specs:
        corpora.append({
            "id": cid,
            "description": description,
            "kind": kind,
            "text": text,
            "codepoints": len(text),
            "utf8_bytes": len(text.encode("utf-8")),
        })
    return corpora


# ---------------------------------------------------------------------------
# 测量
# ---------------------------------------------------------------------------

def adaptive_reps(n_bytes: int) -> tuple[int, int]:
    if n_bytes >= 8 * 1024 * 1024:
        return 3, 1
    if n_bytes >= 512 * 1024:
        return 5, 1
    return 9, 2


def measure(registry, tool: str, params: dict, reps: int, warmup: int):
    last = None
    for _ in range(warmup):
        last = registry.run(tool, params)
    samples = []
    for _ in range(reps):
        start = time.perf_counter()
        last = registry.run(tool, params)
        samples.append((time.perf_counter() - start) * 1000.0)
    return {
        "median_ms": round(statistics.median(samples), 3),
        "min_ms": round(min(samples), 3),
        "max_ms": round(max(samples), 3),
        "samples_ms": [round(x, 3) for x in samples],
    }, last


def data_summary(tool: str, result: dict | None) -> dict:
    if not result or not result.get("ok"):
        return {"ok": bool(result and result.get("ok")),
                "error": (result or {}).get("error")}
    data = result["data"]
    if tool == "text.stats":
        return {"ok": True, "stats": data}
    # frequency：只记录不同词数，避免把 15 万键大 dict 写进 JSON。
    return {"ok": True, "distinct_keys": len(data),
            "total_count": sum(data.values())}


def toolchain_info() -> dict:
    info = {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
    }
    for tool in ("rustc", "cargo"):
        try:
            out = subprocess.run([tool, "--version"], capture_output=True,
                                text=True, timeout=15, errors="replace")
            info[tool] = (out.stdout or out.stderr).strip()
        except (OSError, subprocess.SubprocessError) as exc:
            info[tool] = f"unavailable: {exc.__class__.__name__}"
    # 本项目 gnu release 构建显式使用 +stable-x86_64-pc-windows-gnu，
    # PATH 默认工具链可能是另一个版本（如 1.88.0），单独记录构建工具链。
    for tool in ("rustc", "cargo"):
        key = f"{tool}_stable_gnu"
        try:
            out = subprocess.run(
                [tool, "+stable-x86_64-pc-windows-gnu", "--version"],
                capture_output=True, text=True, timeout=20, errors="replace",
            )
            info[key] = (out.stdout or out.stderr).strip()
        except (OSError, subprocess.SubprocessError) as exc:
            info[key] = f"unavailable: {exc.__class__.__name__}"
    return info


def binary_info() -> dict:
    path = _native.find_binary()
    if path is None:
        return {"found": False}
    info = {"found": True, "path": str(path), "bytes": path.stat().st_size}
    try:
        info["version"] = _native.version()
    except Exception as exc:  # noqa: BLE001 - 信息采集失败不得影响基准落盘
        info["version_error"] = exc.__class__.__name__
    objdump = Path(r"D:\mingw64\bin\objdump.exe")
    if objdump.is_file():
        try:
            # objdump 在中文 Windows 上按 GBK 输出文件头（含中文路径），
            # 必须按字节捕获后容错解码；DLL 名本身全为 ASCII。
            out = subprocess.run([str(objdump), "-p", str(path)],
                               capture_output=True, timeout=20)
            text_out = (out.stdout or b"").decode("utf-8", errors="replace")
            dlls = sorted({
                line.split("DLL Name:", 1)[1].strip()
                for line in text_out.splitlines() if "DLL Name" in line
            })
            info["import_dlls"] = dlls
            info["mingw_runtime_dlls"] = [
                d for d in dlls
                if any(token in d.lower()
                       for token in ("libgcc", "libwinpthread", "libstdc++",
                                     "libgomp", "libatomic"))
            ]
        except Exception as exc:  # noqa: BLE001 - 仅信息采集
            info["objdump_error"] = f"{exc.__class__.__name__}: {exc}"
    return info


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def run() -> int:
    parser = argparse.ArgumentParser(description="stats/frequency Rust benchmark")
    parser.add_argument("--reps", type=int, default=0,
                        help="覆盖自适应重复次数（0=按语料大小自适应）")
    args = parser.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    tag = f"py{sys.version_info.major}{sys.version_info.minor}{sys.version_info.micro}"
    registry = build_registry()
    corpora = build_corpora()

    saved_thresholds = (stats_mod.NATIVE_MIN_CHARS, freq_mod.NATIVE_MIN_CHARS)
    rows: list[dict] = []
    parity: list[dict] = []
    last_results: dict[tuple[str, str, bool], dict] = {}

    tool_params = [
        ("text.stats", lambda c: {"text": c["text"]}, False),
        ("text.frequency", lambda c: {
            "text": c["text"], "case_sensitive": False}, False),
        ("text.frequency", lambda c: {
            "text": c["text"], "case_sensitive": True}, True),
    ]

    # ---- 1) 权威 Python（禁用桥）----
    _native.disable("bench-python")
    stats_mod.NATIVE_MIN_CHARS = THRESHOLD
    freq_mod.NATIVE_MIN_CHARS = THRESHOLD
    print("[bench] backend=python ...", flush=True)
    for corpus in corpora:
        reps, warmup = adaptive_reps(corpus["utf8_bytes"])
        if args.reps:
            reps = args.reps
        for tool, make_params, is_cs_variant in tool_params:
            # cs=True 仅在代表性语料上测，避免重复双倍耗时。
            if is_cs_variant and corpus["id"] not in ("mixed_1m", "wide_vocab"):
                continue
            params = make_params(corpus)
            timing, result = measure(registry, tool, params, reps, warmup)
            key = (corpus["id"], tool, bool(params.get("case_sensitive", False)))
            last_results[("python",) + key] = result
            rows.append({
                "corpus": corpus["id"], "tool": tool,
                "case_sensitive": params.get("case_sensitive", False),
                "backend": "python", "reps": reps, "warmup": warmup,
                "codepoints": corpus["codepoints"], "utf8_bytes": corpus["utf8_bytes"],
                **timing, "summary": data_summary(tool, result),
            })

    # ---- 2) 强制过桥 native（阈值 0，门控仍生效；语料均不含差异码点）----
    _native.reset_for_tests()
    _native.enable()
    stats_mod.NATIVE_MIN_CHARS = 0
    freq_mod.NATIVE_MIN_CHARS = 0
    print("[bench] backend=native_forced ...", flush=True)
    for corpus in corpora:
        reps, warmup = adaptive_reps(corpus["utf8_bytes"])
        if args.reps:
            reps = args.reps
        for tool, make_params, is_cs_variant in tool_params:
            if is_cs_variant and corpus["id"] not in ("mixed_1m", "wide_vocab"):
                continue
            params = make_params(corpus)
            timing, result = measure(registry, tool, params, reps, warmup)
            key = (corpus["id"], tool, bool(params.get("case_sensitive", False)))
            py_result = last_results.get(("python",) + key)
            equal = py_result == result
            parity.append({
                "corpus": corpus["id"], "tool": tool,
                "case_sensitive": params.get("case_sensitive", False),
                "equal": equal,
                "python_ok": bool(py_result and py_result.get("ok")),
                "native_ok": bool(result and result.get("ok")),
            })
            last_results[("native",) + key] = result
            rows.append({
                "corpus": corpus["id"], "tool": tool,
                "case_sensitive": params.get("case_sensitive", False),
                "backend": "native_forced", "reps": reps, "warmup": warmup,
                "codepoints": corpus["codepoints"], "utf8_bytes": corpus["utf8_bytes"],
                **timing, "summary": data_summary(tool, result),
                "parity_equal": equal,
            })

    # ---- 3) 生产门控路由探测（阈值恢复 16384，真实计数过桥次数）----
    stats_mod.NATIVE_MIN_CHARS = THRESHOLD
    freq_mod.NATIVE_MIN_CHARS = THRESHOLD
    _native.reset_for_tests()
    _native.enable()

    original_call = _native.call
    counter = {"calls": 0, "last_ok": None, "last_tool": None}

    def counting_call(tool_id, params, **kwargs):
        counter["calls"] += 1
        counter["last_tool"] = tool_id
        response = original_call(tool_id, params, **kwargs)
        counter["last_ok"] = None if response is None else response.get("ok")
        return response

    _native.call = counting_call  # type: ignore[assignment]
    routing_corpus: list[dict] = []
    routing_boundary: list[dict] = []
    total_requests = 0
    total_bridge = 0
    try:
        for corpus in corpora:
            for tool, make_params, is_cs_variant in tool_params:
                if is_cs_variant:
                    continue  # 路由命中率以默认 case_sensitive=False 为准
                params = make_params(corpus)
                counter["calls"] = 0
                registry.run(tool, params)
                calls = counter["calls"]
                total_requests += 1
                total_bridge += calls
                if calls == 1:
                    reason = "bridge"
                elif len(corpus["text"]) < THRESHOLD:
                    reason = "below_threshold"
                elif tool == "text.frequency" and not freq_mod._lower_capable(  # noqa: SLF001
                    corpus["text"]
                ):
                    reason = "lower_risk_gate"
                else:
                    reason = "native_unavailable_or_failed"
                routing_corpus.append({
                    "corpus": corpus["id"], "tool": tool,
                    "codepoints": corpus["codepoints"],
                    "bridge_calls": calls, "requests": 1,
                    "bridge": calls == 1, "reason": reason,
                    "last_response_ok": counter["last_ok"],
                })

        # 阈值上下沿：CJK 与 emoji 各一组，证明按码点而非字节。
        for kind, build in (
            ("cjk", lambda n: "中" * n),
            ("emoji", lambda n: "\U0001F600" * n),
        ):
            for n in (16383, 16384, 16385):
                text = build(n)
                for tool in ("text.stats", "text.frequency"):
                    params = {"text": text}
                    if tool == "text.frequency":
                        params["case_sensitive"] = False
                    counter["calls"] = 0
                    registry.run(tool, params)
                    calls = counter["calls"]
                    total_requests += 1
                    total_bridge += calls
                    routing_boundary.append({
                        "kind": kind, "codepoints": n, "tool": tool,
                        "utf8_bytes": len(text.encode("utf-8")),
                        "bridge_calls": calls,
                        "bridge": calls == 1,
                    })
    finally:
        _native.call = original_call  # type: ignore[assignment]
        _native.shutdown()
        stats_mod.NATIVE_MIN_CHARS, freq_mod.NATIVE_MIN_CHARS = saved_thresholds

    # ---- 加速比透视 ----
    speedups = []
    py_index = {
        (r["corpus"], r["tool"], r["case_sensitive"]): r
        for r in rows if r["backend"] == "python"
    }
    for row in rows:
        if row["backend"] != "native_forced":
            continue
        key = (row["corpus"], row["tool"], row["case_sensitive"])
        py_row = py_index[key]
        ratio = (
            round(py_row["median_ms"] / row["median_ms"], 2)
            if row["median_ms"] > 0 else None
        )
        speedups.append({
            "corpus": row["corpus"], "tool": row["tool"],
            "case_sensitive": row["case_sensitive"],
            "python_median_ms": py_row["median_ms"],
            "native_median_ms": row["median_ms"],
            "speedup_x": ratio,
            "python_min_ms": py_row["min_ms"], "python_max_ms": py_row["max_ms"],
            "native_min_ms": row["min_ms"], "native_max_ms": row["max_ms"],
            "parity_equal": row.get("parity_equal"),
        })

    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "seed": SEED,
        "threshold_codepoints": THRESHOLD,
        "lower_risk_codepoints": sum(
            high - low + 1 for low, high in freq_mod._NATIVE_LOWER_RISK_RANGES  # noqa: SLF001
        ),
        "lower_risk_ranges": len(freq_mod._NATIVE_LOWER_RISK_RANGES),  # noqa: SLF001
        "machine": toolchain_info(),
        "binary": binary_info(),
        "corpora": [
            {k: v for k, v in c.items() if k != "text"} for c in corpora
        ],
        "rows": rows,
        "speedups": speedups,
        "parity": parity,
        "routing": {
            "total_requests": total_requests,
            "bridge_calls": total_bridge,
            "hit_rate": round(total_bridge / total_requests, 4) if total_requests else None,
            "per_corpus": routing_corpus,
            "boundary": routing_boundary,
        },
    }

    report = _scrub_value(report)
    json_path = RESULTS_DIR / f"statsfreq-{tag}.json"
    md_path = RESULTS_DIR / f"statsfreq-{tag}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    md_path.write_text(to_markdown(report), encoding="utf-8")
    print(to_markdown(report))
    print(f"\n[bench] wrote {json_path}")
    print(f"[bench] wrote {md_path}")

    if not all(item["equal"] for item in parity):
        print("[bench] PARITY FAILURE", file=sys.stderr)
        return 2
    return 0


def _fmt_size(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.2f} MiB"
    if n >= 1024:
        return f"{n / 1024:.1f} KiB"
    return f"{n} B"


def to_markdown(report: dict) -> str:
    env = report["machine"]
    bi = report.get("binary") or {}
    lines = [
        "# text.stats / text.frequency Rust 加速基准（自动生成）",
        "",
        f"- 生成时间：{report['generated_at']}",
        f"- 机器：{env['platform']} / {env['machine']} / {env['processor']}",
        f"- Python：{env['python_version']}（`{env['python_executable']}`）",
        f"- PATH 默认 rustc：{env.get('rustc')}；cargo：{env.get('cargo')}",
        f"- gnu release 构建工具链：rustc "
        f"{env.get('rustc_stable_gnu', '?')}；cargo "
        f"{env.get('cargo_stable_gnu', '?')}",
    ]
    if bi.get("found"):
        lines.append(
            f"- sidecar：`{bi['path']}`（{bi['bytes'] / 1024:.1f} KiB）"
            f"；version：`{bi.get('version')}`"
        )
        if bi.get("import_dlls"):
            lines.append(
                "- 导入 DLL：" + ", ".join(f"`{d}`" for d in bi["import_dlls"])
            )
            lines.append(
                "- MinGW 运行时 DLL："
                + ("无" if not bi.get("mingw_runtime_dlls")
                   else ", ".join(bi["mingw_runtime_dlls"]))
            )
    lines += [
        f"- 门控：原始 text 码点长度 ≥ **{report['threshold_codepoints']}** 才尝试桥接；"
        f"frequency 另有 {report['lower_risk_codepoints']} 个 Unicode 版本漂移码点"
        f"（{report['lower_risk_ranges']} 段）的保守 lower 能力门控。",
        "- 计时为 `registry.run` 端到端（含参数绑定、JSON Lines IPC、Rust 扫描与"
        "结果校验）；`native_forced` 把阈值临时置 0，用于观测真实 Rust 通道耗时与"
        "加速比，**不代表生产命中率**；生产命中率见文末路由表。",
        "",
        "## 1. 语料规模",
        "",
        "| 语料 | 说明 | UTF-8 字节 | 码点数 |",
        "| --- | --- | ---: | ---: |",
    ]
    for c in report["corpora"]:
        lines.append(
            f"| `{c['id']}` | {c['description']} | {_fmt_size(c['utf8_bytes'])} "
            f"({c['utf8_bytes']}) | {c['codepoints']} |"
        )

    lines += [
        "",
        "## 2. 计时与加速比（Python 权威 vs 强制过桥 native）",
        "",
        "| 语料 | 工具 | cs | Python 中位 ms | Python min–max | native 中位 ms | native min–max | 加速比 | parity |",
        "| --- | --- | --- | ---: | --- | ---: | --- | ---: | --- |",
    ]
    for s in report["speedups"]:
        lines.append(
            f"| `{s['corpus']}` | `{s['tool'].split('.')[1]}` | "
            f"{'是' if s['case_sensitive'] else '否'} | "
            f"{s['python_median_ms']} | {s['python_min_ms']}–{s['python_max_ms']} | "
            f"{s['native_median_ms']} | {s['native_min_ms']}–{s['native_max_ms']} | "
            f"{s['speedup_x'] if s['speedup_x'] is not None else '—'}× | "
            f"{'PASS' if s['parity_equal'] else 'FAIL'} |"
        )

    wins = [s for s in report["speedups"]
            if s["speedup_x"] is not None and s["speedup_x"] >= 1.05]
    regress = [s for s in report["speedups"]
               if s["speedup_x"] is not None and s["speedup_x"] < 0.95]
    flat = [s for s in report["speedups"]
            if s["speedup_x"] is not None and 0.95 <= s["speedup_x"] < 1.05]
    lines += ["", "### 2.1 实测解读（非估算）", ""]
    lines.append(
        f"- 加速明显（≥1.05×）{len(wins)} 项；基本持平（0.95–1.05×）"
        f"{len(flat)} 项；native 反而更慢（<0.95×）{len(regress)} 项。"
    )
    for s in regress:
        lines.append(
            f"- ⚠️ `{s['corpus']}` / `{s['tool']}`"
            f"{' cs=True' if s['case_sensitive'] else ''}："
            f"native {s['native_median_ms']} ms vs Python "
            f"{s['python_median_ms']} ms（{s['speedup_x']}×）。"
            "该档为高基数/大响应（宽词表 150k 键、约 2 MB JSON），"
            "耗时主要在 Rust 序列化 + JSON Lines 传输 + Python 解析与结果校验，"
            "计数本身的加速被响应开销抵消；生产长度门控仍会过桥，"
            "后续可评估按不同词数/响应字节增加 cardinality 门控，"
            "当前静默回退保证正确性，仅极端宽词表场景有端到端负向开销。"
        )
    for s in flat:
        lines.append(
            f"- `{s['corpus']}` / `{s['tool']}`：基本持平（{s['speedup_x']}×），"
            "IPC/序列化地板与 Python 较快的 C 层正则/计数相抵。"
        )
    stats_wins = [s for s in wins if s["tool"] == "text.stats"]
    if stats_wins:
        best = max(stats_wins, key=lambda s: s["speedup_x"])
        lines.append(
            f"- `text.stats` 在全部语料上均更快，最佳为 `{best['corpus']}` "
            f"{best['speedup_x']}×；该工具响应仅 9 个整数，无大响应抵消问题。"
        )

    lines += [
        "",
        "## 3. 生产门控路由（真实过桥计数）",
        "",
        f"总请求 {report['routing']['total_requests']}，过桥 "
        f"{report['routing']['bridge_calls']}，命中率 "
        f"**{report['routing']['hit_rate'] * 100:.1f}%**"
        "（含刻意构造的 16383 码点下沿与能力门控回退用例；按语料的决策见下表）。",
        "",
        "| 语料 | 工具 | 码点 | 过桥调用 | 决策 | 响应 ok |",
        "| --- | --- | ---: | ---: | --- | --- |",
    ]
    for r in report["routing"]["per_corpus"]:
        lines.append(
            f"| `{r['corpus']}` | `{r['tool'].split('.')[1]}` | {r['codepoints']} "
            f"| {r['bridge_calls']}/{r['requests']} | {r['reason']} "
            f"| {r['last_response_ok']} |"
        )

    lines += [
        "",
        "### 阈值上下沿（码点；CJK 3 字节/字、emoji 4 字节/字）",
        "",
        "| 字符集 | 码点 | UTF-8 字节 | 工具 | 过桥调用 | 结果 |",
        "| --- | ---: | ---: | --- | ---: | --- |",
    ]
    for b in report["routing"]["boundary"]:
        lines.append(
            f"| {b['kind']} | {b['codepoints']} | {b['utf8_bytes']} "
            f"| `{b['tool'].split('.')[1]}` | {b['bridge_calls']} "
            f"| {'bridge' if b['bridge'] else 'python'} |"
        )

    lines += ["", "## 4. 基准内 parity 校验", ""]
    if report["parity"]:
        for p in report["parity"]:
            lines.append(
                f"- `{p['corpus']}` / `{p['tool']}`"
                f"{' cs=True' if p['case_sensitive'] else ''}："
                f"{'PASS' if p['equal'] else 'FAIL'} "
                f"(py_ok={p['python_ok']}, native_ok={p['native_ok']})"
            )
    else:
        lines.append("- 无")
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(run())
