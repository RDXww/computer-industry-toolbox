"""Rust 受控试点波测试：桥接/熔断/超时/孤儿回收 + 真实 sidecar parity。

分层：
1. 假 sidecar（sys.executable 跑 TEMP 下 Python 脚本）的 10 类桥接用例
   始终运行，不依赖 Rust 构建；
2. 阈值路由（monkeypatch 桥调用计数）始终运行；
3. 真实 gnu 二进制的完整返回 dict parity（含双语 message 与错误 field）
   仅在发现 toolbox-native 时运行（skipUnless）；
4. core/ 不得依赖桥的架构守卫。
"""

from __future__ import annotations

import json
import os
import queue
import random
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from toolbox.core import ToolError
from toolbox.tools import _native, build_registry
from toolbox.tools.text import diff as diff_mod
from toolbox.tools.text import frequency as freq_mod
from toolbox.tools.text import stats as stats_mod
from toolbox.tools.interpreter import stack_vm as vm_mod

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_VM = ROOT / "tests" / "fixtures" / "print_1_to_5.asm"

FAKE_SIDECAR = r'''
import json, os, sys, time

mode = os.environ.get("FAKE_MODE", "echo")
if "--version" in sys.argv:
    print("toolbox-native 0.1.0-fake rustc 1.88.0-fake target x86_64-pc-windows-gnu")
    sys.exit(0)

if mode == "count_exit":
    with open(os.environ["FAKE_COUNT_FILE"], "a", encoding="utf-8") as handle:
        handle.write("spawned\n")
    sys.exit(1)
if mode == "exit":
    sys.exit(1)
if mode == "slow":
    time.sleep(10)
    sys.exit(0)

for raw in sys.stdin:
    raw = raw.strip()
    if not raw:
        continue
    try:
        request = json.loads(raw)
    except Exception:
        # 与真实 Rust sidecar 相同的容错契约：坏行回 id:null 错误并继续服务。
        print(json.dumps({"id": None, "ok": False,
                          "error": {"code": "invalid_request"}}), flush=True)
        continue
    request_id = request.get("id")
    if mode == "garbage":
        print("this-is-not-json", flush=True)
        continue
    if mode == "missingdata":
        print(json.dumps({"id": request_id, "ok": True}), flush=True)
        continue
    if mode == "wrongid":
        print(json.dumps({"id": "other-id", "ok": True, "data": {}}), flush=True)
        continue
    if mode == "business_error":
        print(json.dumps({"id": request_id, "ok": False,
                          "error": {"code": "vm_stack_underflow", "field": "3"}}), flush=True)
        continue
    print(json.dumps({"id": request_id, "ok": True,
                      "data": {"echo": request.get("params"),
                               "tool": request.get("tool")}}, ensure_ascii=False), flush=True)
'''


class _BridgeMixin:
    def setUp(self):
        self._env_patcher = mock.patch.dict(os.environ, {}, clear=False)
        self._env_patcher.start()
        for key in (
            "TOOLBOX_NO_NATIVE", "TOOLBOX_NATIVE_BIN", "TOOLBOX_NATIVE_TIMEOUT",
            "TOOLBOX_NATIVE_RESTART", "FAKE_MODE", "FAKE_COUNT_FILE",
        ):
            os.environ.pop(key, None)
        _native.reset_for_tests()
        self.temp_dir = tempfile.TemporaryDirectory(prefix="toolbox-native-test-")
        self.fake = Path(self.temp_dir.name) / "fake_sidecar.py"
        self.fake.write_text(FAKE_SIDECAR, encoding="utf-8")
        os.environ["TOOLBOX_NATIVE_BIN"] = str(self.fake)

    def tearDown(self):
        _native.reset_for_tests()
        self._env_patcher.stop()
        self.temp_dir.cleanup()

    def set_mode(self, mode: str) -> None:
        os.environ["FAKE_MODE"] = mode

    def start_raw_fake(self):
        """直接拉起假 sidecar（不经桥），用于 sidecar 协议容错用例。"""
        proc = subprocess.Popen(
            [sys.executable, str(self.fake)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", bufsize=1, shell=False,
        )
        lines: "queue.Queue[str | None]" = queue.Queue()

        def reader():
            try:
                for line in proc.stdout:
                    lines.put(line)
            finally:
                lines.put(None)

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        return proc, lines


class BridgeLifecycleTests(_BridgeMixin, unittest.TestCase):
    def test_01_version_handshake(self):
        version = _native.version()
        self.assertIsNotNone(version)
        self.assertIn("toolbox-native 0.1.0-fake", version)
        self.assertIn("x86_64-pc-windows-gnu", version)

    def test_02_normal_json_request_response_and_id(self):
        response = _native.call("text.diff", {"old": "a", "new": "b"})
        self.assertIsNotNone(response)
        self.assertTrue(response["ok"])
        self.assertEqual(response["id"], response["id"])  # id 原样回带（存在性）
        self.assertEqual(response["data"]["echo"], {"old": "a", "new": "b"})
        self.assertEqual(response["data"]["tool"], "text.diff")

    def test_03_sidecar_survives_bad_json_line_and_continues(self):
        # 契约级：坏请求行 → id:null 错误响应，进程不退出，后续合法请求正常。
        proc, lines = self.start_raw_fake()
        try:
            proc.stdin.write("{broken json\n")
            proc.stdin.flush()
            first = json.loads(lines.get(timeout=5))
            self.assertFalse(first["ok"])
            self.assertIsNone(first["id"])
            self.assertEqual(first["error"]["code"], "invalid_request")

            proc.stdin.write(json.dumps({"id": "req-2", "tool": "text.diff",
                                         "params": {"old": "x", "new": "y"}}) + "\n")
            proc.stdin.flush()
            second = json.loads(lines.get(timeout=5))
            self.assertTrue(second["ok"], second)
            self.assertEqual(second["id"], "req-2")
            self.assertIsNone(proc.poll())
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def test_04_immediate_exit_returns_none_without_raising(self):
        self.set_mode("exit")
        response = _native.call("text.diff", {"old": "a", "new": "b"})
        self.assertIsNone(response)
        self.assertTrue(_native._circuit_open)  # noqa: SLF001

    def test_05_garbage_and_missing_data_fallback(self):
        for mode in ("garbage", "missingdata"):
            with self.subTest(mode=mode):
                _native.reset_for_tests()
                os.environ["TOOLBOX_NATIVE_BIN"] = str(self.fake)
                self.set_mode(mode)
                response = _native.call("text.diff", {"old": "a", "new": "b"})
                self.assertIsNone(response)
                self.assertTrue(_native._circuit_open)  # noqa: SLF001

    def test_06_timeout_kills_and_reaps_child(self):
        self.set_mode("slow")
        proc, _ = _native._ensure_process()  # noqa: SLF001
        self.assertIsNone(proc.poll())
        response = _native.call("text.diff", {"old": "a", "new": "b"}, timeout=0.5)
        self.assertIsNone(response)
        # 超时后 kill+wait：Popen 对象已回收（poll 非 None），桥内引用已清空。
        self.assertIsNotNone(proc.poll())
        self.assertIsNone(_native._proc)  # noqa: SLF001

    def test_07_disabled_by_env_and_by_disable_does_not_start(self):
        os.environ["TOOLBOX_NO_NATIVE"] = "1"
        self.assertFalse(_native.is_enabled())
        self.assertIsNone(_native.call("text.diff", {"old": "a", "new": "b"}))
        self.assertIsNone(_native._proc)  # noqa: SLF001

        os.environ.pop("TOOLBOX_NO_NATIVE")
        _native.enable()
        _native.disable("unit test")
        self.assertFalse(_native.is_enabled())
        self.assertIsNone(_native.call("text.diff", {"old": "a", "new": "b"}))
        self.assertIsNone(_native._proc)  # noqa: SLF001

    def test_08_circuit_breaker_does_not_relaunch(self):
        counter = Path(self.temp_dir.name) / "spawns.txt"
        os.environ["FAKE_COUNT_FILE"] = str(counter)
        self.set_mode("count_exit")
        self.assertIsNone(_native.call("text.diff", {"old": "a", "new": "b"}))
        self.assertIsNone(_native.call("text.diff", {"old": "a", "new": "b"}))
        self.assertTrue(counter.exists())
        self.assertEqual(counter.read_text(encoding="utf-8").count("spawned"), 1)

    def test_09_shutdown_terminates_child_without_orphan(self):
        response = _native.call("text.diff", {"old": "a", "new": "b"})
        self.assertIsNotNone(response)
        proc = _native._proc  # noqa: SLF001
        self.assertIsNotNone(proc)
        self.assertIsNone(proc.poll())
        _native.shutdown()
        self.assertIsNotNone(proc.poll())
        self.assertIsNone(_native._proc)  # noqa: SLF001

    def test_10_id_mismatch_rejected(self):
        self.set_mode("wrongid")
        response = _native.call("text.diff", {"old": "a", "new": "b"}, timeout=2.0)
        self.assertIsNone(response)
        self.assertTrue(_native._circuit_open)  # noqa: SLF001

    def test_business_error_response_passthrough_shape(self):
        self.set_mode("business_error")
        response = _native.call("interpreter.stack_vm", {"program": "pop", "step_limit": 100000})
        self.assertIsNotNone(response)
        self.assertFalse(response["ok"])
        error = _native.error_to_tool_error(response, vm_mod._NATIVE_ERROR_CODES)  # noqa: SLF001
        self.assertIsInstance(error, ToolError)
        self.assertEqual(error.code, "vm_stack_underflow")
        self.assertEqual(error.field, "3")

    def test_unknown_error_code_rejected_for_fallback(self):
        response = {"ok": False, "error": {"code": "not_a_real_code", "field": "1"}}
        self.assertIsNone(_native.error_to_tool_error(response, vm_mod._NATIVE_ERROR_CODES))  # noqa: SLF001


def _hard_diff_pair(n_lines: int = 600, pool_size: int = 48, seed: int = 20261228,
                    mutations: int = 90) -> tuple[str, str]:
    """混合词表 + 增删改：共享过滤后中段仍接近全量（cells 远超 20000），
    且总字符数超过 16 KiB，是真正应过桥的硬 LCS 形态。"""
    rng = random.Random(seed)
    pool = [f"line-{i:04d}-alpha-beta-gamma-delta" for i in range(pool_size)]
    old_lines = [rng.choice(pool) for _ in range(n_lines)]
    new_lines = list(old_lines)
    for _ in range(mutations):
        op = rng.random()
        if op < 0.4 and new_lines:
            new_lines.pop(rng.randrange(len(new_lines)))
        elif op < 0.7:
            new_lines.insert(rng.randrange(len(new_lines) + 1), rng.choice(pool))
        elif new_lines:
            new_lines[rng.randrange(len(new_lines))] = rng.choice(pool)
    return "\n".join(old_lines), "\n".join(new_lines)


class ThresholdRoutingTests(unittest.TestCase):
    def setUp(self):
        _native.reset_for_tests()
        self.registry = build_registry()

    def tearDown(self):
        _native.reset_for_tests()

    def test_diff_below_char_threshold_does_not_call_bridge(self):
        with mock.patch.object(_native, "call") as mocked:
            result = diff_mod._run(old="a\nb", new="a\nc")
        mocked.assert_not_called()
        self.assertTrue(result["ok"])
        self.assertEqual(result, diff_mod._run_python(old="a\nb", new="a\nc"))

    def test_diff_threshold_constants_locked(self):
        # 阈值由 benchmarks/probe_thresholds.py 实测锁定，改动须同步基准与文档。
        self.assertEqual(diff_mod.NATIVE_MIN_TOTAL_CHARS, 16 * 1024)
        self.assertEqual(diff_mod.NATIVE_MIN_LCS_CELLS, 20_000)

    def test_diff_above_both_gates_calls_bridge_and_uses_data(self):
        old, new = _hard_diff_pair()
        self.assertGreaterEqual(len(old) + len(new), diff_mod.NATIVE_MIN_TOTAL_CHARS)
        before, after, common_old, common_new = diff_mod._prepare(old, new)  # noqa: SLF001
        cells = diff_mod._middle_cells(common_old, common_new)  # noqa: SLF001
        self.assertGreaterEqual(cells, diff_mod.NATIVE_MIN_LCS_CELLS)
        native_data = [{"op": "unchanged", "text": "x"}]
        with mock.patch.object(
            _native, "call",
            return_value={"ok": True, "data": native_data},
        ) as mocked:
            result = diff_mod._run(old=old, new=new)
        mocked.assert_called_once_with("text.diff", {"old": old, "new": new})
        self.assertEqual(result, {"ok": True, "data": native_data})

    def test_diff_prefix_heavy_large_input_skips_bridge(self):
        # 1200 行完全相同 + 尾部微增：字符数远超 16 KiB，但裁剪后中段 cells=0，
        # Python 廉价路径亚毫秒完成，不得为 IPC/JSON 地板付费。
        line = "重复行内容 alpha beta gamma delta\n"
        old = line * 1200
        new = line * 1180 + "新增的一行\n"
        self.assertGreaterEqual(len(old) + len(new), diff_mod.NATIVE_MIN_TOTAL_CHARS)
        before, after, common_old, common_new = diff_mod._prepare(old, new)  # noqa: SLF001
        self.assertEqual(diff_mod._middle_cells(common_old, common_new), 0)  # noqa: SLF001
        with mock.patch.object(_native, "call") as mocked:
            result = diff_mod._run(old=old, new=new)
        mocked.assert_not_called()
        self.assertEqual(result, diff_mod._run_python(old=old, new=new))

    def test_diff_small_chars_but_large_cells_still_skipped_by_char_gate(self):
        # 字符门是第一道廉价地板：总字符不足时即使 cells 大也不过桥。
        old, new = _hard_diff_pair(n_lines=190, mutations=28)
        total = len(old) + len(new)
        self.assertLess(total, diff_mod.NATIVE_MIN_TOTAL_CHARS)
        _, _, common_old, common_new = diff_mod._prepare(old, new)  # noqa: SLF001
        self.assertGreaterEqual(
            diff_mod._middle_cells(common_old, common_new),  # noqa: SLF001
            diff_mod.NATIVE_MIN_LCS_CELLS,
        )
        with mock.patch.object(_native, "call") as mocked:
            diff_mod._run(old=old, new=new)
        mocked.assert_not_called()

    def test_middle_cells_mirrors_trim_semantics(self):
        self.assertEqual(diff_mod._middle_cells(["x"] * 100, ["x"] * 90), 0)  # noqa: SLF001
        self.assertEqual(diff_mod._middle_cells(["a", "b"], ["b", "a"]), 4)  # noqa: SLF001
        self.assertEqual(
            diff_mod._middle_cells(["a", "b", "c"], ["a", "x", "c"]), 1  # noqa: SLF001
        )

    def test_diff_native_none_falls_back_to_python(self):
        old, new = _hard_diff_pair()
        with mock.patch.object(_native, "call", return_value=None) as mocked:
            result = diff_mod._run(old=old, new=new)
        mocked.assert_called_once()
        self.assertEqual(result, diff_mod._run_python(old=old, new=new))

    def test_vm_below_threshold_does_not_call_bridge(self):
        with mock.patch.object(_native, "call") as mocked:
            result = vm_mod._run(program="halt", step_limit=1)
        mocked.assert_not_called()
        self.assertTrue(result["ok"])

    def test_vm_above_threshold_calls_bridge_success(self):
        with mock.patch.object(
            _native, "call",
            return_value={"ok": True, "data": {"steps": 1, "output": "", "stack": [],
                                               "instructions": []}},
        ) as mocked:
            result = vm_mod._run(program="halt", step_limit=vm_mod.NATIVE_MIN_STEPS)
        mocked.assert_called_once()
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["steps"], 1)

    def test_vm_known_business_error_raises_tool_error(self):
        response = {"ok": False, "error": {"code": "vm_stack_underflow", "field": "3"}}
        with mock.patch.object(_native, "call", return_value=response):
            with self.assertRaises(ToolError) as context:
                vm_mod._run(program="pop", step_limit=vm_mod.NATIVE_MIN_STEPS)
        self.assertEqual(context.exception.code, "vm_stack_underflow")
        self.assertEqual(context.exception.field, "3")

    def test_vm_unknown_error_falls_back_to_python(self):
        response = {"ok": False, "error": {"code": "not_a_real_code"}}
        with mock.patch.object(_native, "call", return_value=response):
            result = vm_mod._run(program="halt", step_limit=vm_mod.NATIVE_MIN_STEPS)
        self.assertTrue(result["ok"])

    def test_core_does_not_import_native_bridge(self):
        core_dir = ROOT / "toolbox" / "core"
        for path in core_dir.glob("*.py"):
            self.assertNotIn("_native", path.read_text(encoding="utf-8"), path.name)

    def test_tool_count_unchanged(self):
        self.assertEqual(len(self.registry.list_tools()), 59)


class StatsFrequencyRoutingTests(_BridgeMixin, unittest.TestCase):
    """始终运行：码点阈值上下沿、lower 能力门控、异常/错误信封静默回退（mock 桥）。"""

    def setUp(self):
        super().setUp()
        _native.enable()

    def test_threshold_constants_and_empty_error_codes_locked(self):
        # 与 docs/RUST_PLAN.md §12 门初值一致；两工具均为单文本输入，阈值 16384 码点。
        self.assertEqual(stats_mod.NATIVE_MIN_CHARS, 16 * 1024)
        self.assertEqual(freq_mod.NATIVE_MIN_CHARS, 16 * 1024)
        # 两工具无业务错误分支，白名单为空 frozenset（与 diff 模式一致）。
        self.assertEqual(stats_mod._NATIVE_ERROR_CODES, frozenset())  # noqa: SLF001
        self.assertEqual(freq_mod._NATIVE_ERROR_CODES, frozenset())  # noqa: SLF001

    def test_stats_below_threshold_does_not_call_bridge(self):
        text = "中文 English " * 100  # 1300 码点，远低于阈值
        self.assertLess(len(text), stats_mod.NATIVE_MIN_CHARS)
        with mock.patch.object(_native, "call") as mocked:
            result = stats_mod._run(text=text)
        mocked.assert_not_called()
        self.assertEqual(result, stats_mod._run_python(text=text))

    def test_stats_above_threshold_calls_bridge_with_exact_params(self):
        text = "中文 English " * 2000  # 18000 码点
        self.assertGreaterEqual(len(text), stats_mod.NATIVE_MIN_CHARS)
        native_data = {"characters": len(text), "words": 1}
        with mock.patch.object(
            _native, "call", return_value={"ok": True, "data": native_data}
        ) as mocked:
            result = stats_mod._run(text=text)
        mocked.assert_called_once_with("text.stats", {"text": text})
        self.assertEqual(result, {"ok": True, "data": native_data})

    def test_frequency_passes_case_sensitive_and_uses_data(self):
        text = "Hello 中文 " * 2000
        for case_sensitive in (False, True):
            with self.subTest(case_sensitive=case_sensitive):
                native_data = {"hello": 1}
                with mock.patch.object(
                    _native, "call", return_value={"ok": True, "data": native_data}
                ) as mocked:
                    result = freq_mod._run(text=text, case_sensitive=case_sensitive)
                mocked.assert_called_once_with(
                    "text.frequency",
                    {"text": text, "case_sensitive": case_sensitive},
                )
                self.assertEqual(result, {"ok": True, "data": native_data})

    def test_threshold_boundary_is_codepoints_not_bytes(self):
        # CJK 每码点 3 字节、emoji 每码点 4 字节；门控必须按 len(text) 码点。
        builders = {
            "cjk": lambda n: "中" * n,
            "emoji": lambda n: "\U0001F600" * n,
        }
        for kind, build in builders.items():
            for n in (16383, 16384, 16385):
                text = build(n)
                self.assertEqual(len(text), n)
                self.assertNotEqual(len(text.encode("utf-8")), n)
                expected_calls = 1 if n >= 16384 else 0
                with self.subTest(tool="stats", kind=kind, n=n):
                    with mock.patch.object(
                        _native, "call", return_value={"ok": True, "data": {}}
                    ) as mocked:
                        stats_mod._run(text=text)
                    self.assertEqual(mocked.call_count, expected_calls)
                with self.subTest(tool="frequency", kind=kind, n=n):
                    with mock.patch.object(
                        _native, "call", return_value={"ok": True, "data": {}}
                    ) as mocked:
                        freq_mod._run(text=text, case_sensitive=False)
                    self.assertEqual(mocked.call_count, expected_calls)

    def test_lower_risk_table_covers_exactly_75_codepoints(self):
        # 用编译好的字符类正则一次性扫描全部合法码点，锁定 spike 差异集规模。
        all_codepoints = "".join(
            chr(cp) for cp in range(0x110000) if not (0xD800 <= cp <= 0xDFFF)
        )
        matched = freq_mod._LOWER_RISK_RE.findall(all_codepoints)  # noqa: SLF001
        self.assertEqual(len(matched), 75)
        table_size = sum(
            high - low + 1
            for low, high in freq_mod._NATIVE_LOWER_RISK_RANGES  # noqa: SLF001
        )
        self.assertEqual(table_size, 75)
        for low, high in freq_mod._NATIVE_LOWER_RISK_RANGES:  # noqa: SLF001
            for cp in {low, (low + high) // 2, high}:
                self.assertFalse(
                    freq_mod._lower_capable(chr(cp)), hex(cp)  # noqa: SLF001
                )
        # 经典特殊大小写/非汉字字符与常见 Unicode 均不在差异集（或被分词器丢弃），
        # 能力门控应放行，避免把 café/İSTANBUL 等真实文本误判为不可过桥。
        for sample in ("İ", "ß", "ﬁ", "é", "ï", "中", "😀", "カ", "한",
                       "’", "'", "A", "0", "，", "。", "\u2028"):
            self.assertTrue(
                freq_mod._lower_capable(sample), repr(sample)  # noqa: SLF001
            )

    def test_frequency_gate_blocks_risk_codepoint_and_falls_back(self):
        risk = chr(freq_mod._NATIVE_LOWER_RISK_RANGES[0][0])  # noqa: SLF001
        text = ("abc 中文 " * 2500) + risk
        self.assertGreaterEqual(len(text), freq_mod.NATIVE_MIN_CHARS)
        self.assertFalse(freq_mod._lower_capable(text))  # noqa: SLF001
        expected = freq_mod._run_python(text=text, case_sensitive=False)
        with mock.patch.object(_native, "call") as mocked:
            result = freq_mod._run(text=text, case_sensitive=False)
        mocked.assert_not_called()
        self.assertEqual(result, expected)

    def test_frequency_gate_skipped_when_case_sensitive(self):
        risk = chr(freq_mod._NATIVE_LOWER_RISK_RANGES[0][0])  # noqa: SLF001
        text = ("abc 中文 " * 2500) + risk
        with mock.patch.object(
            _native, "call", return_value={"ok": True, "data": {}}
        ) as mocked:
            freq_mod._run(text=text, case_sensitive=True)
        mocked.assert_called_once()

    def test_frequency_gate_can_be_patched_open(self):
        text = "abc " * 5000
        with mock.patch.object(freq_mod, "_lower_capable", return_value=True), \
                mock.patch.object(
                    _native, "call", return_value={"ok": True, "data": {"a": 1}}
                ) as mocked:
            freq_mod._run(text=text, case_sensitive=False)
        mocked.assert_called_once()

    def test_bridge_exception_none_and_error_envelope_fallback(self):
        text = "abc 中文 " * 2500
        encode_error = UnicodeEncodeError("utf-8", "\ud800", 0, 1, "surrogates not allowed")
        for side_effect in (encode_error, RuntimeError("boom")):
            with self.subTest(exc=type(side_effect).__name__):
                with mock.patch.object(_native, "call", side_effect=side_effect):
                    result = stats_mod._run(text=text)
                self.assertEqual(result, stats_mod._run_python(text=text))
        for response in (
            None,
            {"ok": False, "error": {"code": "invalid_text"}},
        ):
            with self.subTest(response=response):
                with mock.patch.object(_native, "call", return_value=response):
                    result = freq_mod._run(text=text, case_sensitive=False)
                self.assertEqual(
                    result, freq_mod._run_python(text=text, case_sensitive=False)
                )

    def test_disabled_does_not_call_bridge(self):
        _native.disable("unit-test")
        text = "abc " * 5000
        with mock.patch.object(_native, "call") as mocked:
            stats_mod._run(text=text)
            freq_mod._run(text=text, case_sensitive=False)
        mocked.assert_not_called()


class StatsFrequencyFakeBridgeTests(_BridgeMixin, unittest.TestCase):
    """假 sidecar 下两工具 _run 的完整桥接生命周期（阈值补丁置 0，始终过桥）。"""

    def setUp(self):
        super().setUp()
        self._patches = [
            mock.patch.object(stats_mod, "NATIVE_MIN_CHARS", 0),
            mock.patch.object(freq_mod, "NATIVE_MIN_CHARS", 0),
        ]
        for patcher in self._patches:
            patcher.start()

    def tearDown(self):
        for patcher in self._patches:
            patcher.stop()
        super().tearDown()

    def test_success_echo_for_both_tools(self):
        stats_text = "中文 hello"
        result = stats_mod._run(text=stats_text)
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["tool"], "text.stats")
        self.assertEqual(result["data"]["echo"], {"text": stats_text})

        freq_text = "Hello 中"
        result = freq_mod._run(text=freq_text, case_sensitive=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["tool"], "text.frequency")
        self.assertEqual(
            result["data"]["echo"],
            {"text": freq_text, "case_sensitive": True},
        )

    def test_timeout_kills_reaps_and_falls_back_to_python(self):
        self.set_mode("slow")
        os.environ["TOOLBOX_NATIVE_TIMEOUT"] = "1.0"
        text = "hello 中文 " * 100
        started = time.perf_counter()
        result = freq_mod._run(text=text, case_sensitive=False)
        elapsed = time.perf_counter() - started
        self.assertGreaterEqual(elapsed, 0.9)  # 至少等满超时（下限钳到 1s）
        self.assertEqual(result, freq_mod._run_python(text=text, case_sensitive=False))
        self.assertIsNone(_native._proc)  # noqa: SLF001
        self.assertTrue(_native._circuit_open)  # noqa: SLF001

    def test_garbage_and_missing_data_fallback_for_both_tools(self):
        for mode in ("garbage", "missingdata"):
            for label, run, expected in (
                ("stats", lambda: stats_mod._run(text="abc 中文"),
                 stats_mod._run_python(text="abc 中文")),
                ("frequency",
                 lambda: freq_mod._run(text="abc 中文", case_sensitive=False),
                 freq_mod._run_python(text="abc 中文", case_sensitive=False)),
            ):
                with self.subTest(mode=mode, tool=label):
                    _native.reset_for_tests()
                    os.environ["TOOLBOX_NATIVE_BIN"] = str(self.fake)
                    self.set_mode(mode)
                    result = run()
                    self.assertEqual(result, expected)
                    self.assertTrue(_native._circuit_open)  # noqa: SLF001

    def test_circuit_recovery_via_enable_and_restart_env(self):
        # 熔断后 enable() 清熔断并重新拉起（测试/基准的恢复路径）。
        self.set_mode("exit")
        self.assertEqual(
            stats_mod._run(text="abc"), stats_mod._run_python(text="abc")
        )
        self.assertTrue(_native._circuit_open)  # noqa: SLF001
        _native.enable()
        self.set_mode("echo")
        result = stats_mod._run(text="abc")
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["tool"], "text.stats")

        # TOOLBOX_NATIVE_RESTART=1 可在不手动 enable 的情况下强制重启一次。
        _native.reset_for_tests()
        self.set_mode("exit")
        self.assertIsNone(_native.call("text.stats", {"text": "abc"}))
        self.assertTrue(_native._circuit_open)  # noqa: SLF001
        os.environ["TOOLBOX_NATIVE_RESTART"] = "1"
        self.set_mode("echo")
        response = _native.call("text.stats", {"text": "abc"})
        self.assertIsNotNone(response)
        self.assertTrue(response["ok"])

    def test_concurrent_calls_serialized_without_cross_talk(self):
        barrier = threading.Barrier(8)
        errors: list[str] = []

        def worker(worker_id: int) -> None:
            try:
                barrier.wait(timeout=10)
                for round_index in range(15):
                    token = f"w{worker_id:02d}r{round_index:02d}"
                    text = f"{token} 中文 hello " * 20
                    stats_result = stats_mod._run(text=text)
                    if stats_result["data"]["echo"]["text"] != text:
                        errors.append(f"stats {worker_id}/{round_index}")
                    freq_result = freq_mod._run(text=text, case_sensitive=False)
                    if freq_result["data"]["echo"]["text"] != text:
                        errors.append(f"frequency {worker_id}/{round_index}")
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
        self.assertEqual(errors, [])
        if _native._proc is not None:  # noqa: SLF001
            self.assertIsNone(_native._proc.poll())  # noqa: SLF001

    def test_shutdown_reaps_child_without_orphan(self):
        stats_mod._run(text="abc")
        proc = _native._proc  # noqa: SLF001
        self.assertIsNotNone(proc)
        self.assertIsNone(proc.poll())
        _native.shutdown()
        self.assertIsNotNone(proc.poll())
        self.assertIsNone(_native._proc)  # noqa: SLF001


def _diff_fuzz_cases():
    rng = random.Random(20261228)
    cases = []
    pool = [f"line-{i}" for i in range(40)] + ["中文", "Café", "🙂"]
    for _ in range(40):
        n = rng.randint(0, 120)
        old = [rng.choice(pool) for _ in range(n)]
        new = list(old)
        for _ in range(rng.randint(0, 20)):
            op = rng.random()
            if op < 0.4 and new:
                new.pop(rng.randrange(len(new)))
            elif op < 0.7:
                new.insert(rng.randrange(len(new) + 1), rng.choice(pool))
            elif new:
                new[rng.randrange(len(new))] = rng.choice(pool)
        cases.append(("\n".join(old), "\n".join(new)))
    return cases


DIFF_PARITY_CASES = [
    ("", ""),
    ("", "a"),
    ("a\n", ""),
    ("同一行\n\n同一行\n", "同一行\n\n同一行\n"),
    ("甲\n乙", "A\nB"),
    ("头\r\n x\r\n尾\r\n", "头\nx\n尾"),
    ("ABCD", "BCDA"),
    ("ABCBDAB", "BDCABA"),
    ("你好\nworld\r\n𠀀\n", "你好\nWORLD\n𠀀\n"),
    ("a\vb\fc\x1cd\x1de\x1ef\u0085g\u2028h\u2029i\n",
     "a\vb\fc\x1cd\x1de\x1ef\u0085g\u2028h\u2029i\n"),
    ("\n".join(["x"] * 500), "\n".join(["x"] * 499 + ["y"])),
    ("\n".join(["重复行"] * 2000), "\n".join(["重复行"] * 1990 + ["新行"] * 10)),
] + _diff_fuzz_cases()

VM_PARITY_CASES = [
    (FIXTURE_VM.read_text(encoding="utf-8"), 45),
    (FIXTURE_VM.read_text(encoding="utf-8"), 44),
    ("PUSH -3 ; first\r\n\r\npush +2\nsub\ndup\nprint\nhalt\npop", 100000),
    ("; empty", 100000),
    ("pop\ninvalid", 100000),
    ("push", 100000),
    ("push 1 2", 100000),
    ("pop 1", 100000),
    ("1bad: halt", 100000),
    ("loop: dup\nloop: halt", 100000),
    ("halt\njmp missing", 100000),
    ("jz end\nend:", 100000),
    ("pop", 100000),
    ("dup", 100000),
    ("print", 100000),
    ("here: jz here", 100000),
    ("push 1\nadd", 100000),
    ("push 1\nsub", 100000),
    ("push 9223372036854775808", 100000),
    ("push -9223372036854775808\npush 1\nsub", 100000),
    ("again: jmp again", 5),
    ("loop: push 1\njmp loop", 150000),
    ("loop: push -9223372036854775808\nprint\njmp loop", 150000),
    ("push 9223372036854775807\npush 1\nadd\nprint\nhalt", 100000),
    ("push -9223372036854775808\nprint\nhalt", 100000),
    ("push 1\npop\nhalt", 0),
    ("halt", 10_000_001),
    (" " * 1_048_577, 10_000_000),
    ("halt\n" * 65_537, 10_000_000),
    # 约 100 万步成功循环（5n+2 步）
    ("push 200000\nloop:\npush 1\nsub\ndup\njz done\njmp loop\ndone:\npop\nhalt\n", 10_000_000),
]


# 覆盖 str.splitlines() 全部边界（\r\n 合并、裸 \r、\v\f\x1c-\x1e\x85\u2028\u2029）、
# 末尾换行不产生尾空行、空串为 []，以及分词/汉字过滤/撇号/emoji/扩展区汉字等口径。
STATS_PARITY_CASES = [
    "",
    "\n",
    "\r",
    "\r\n",
    "a\n",
    "a\r",
    "a\r\n",
    "a\nb",
    "a\nb\n",
    "a\n\nb",
    "\n\na",
    "a\n\n",
    "\r\n\r\n",
    "\n\r",
    "\n\r\n",
    "a\vb\fc\x1cd\x1de\x1ef\u0085g\u2028h\u2029i",
    "\x0b",
    "\x0c",
    "\x1c",
    "\x1d",
    "\x1e",
    "\x85",
    "\u2028",
    "\u2029",
    "中文测试，English don't don’t 123 digits 456.",
    "Hello world! Hello 世界。",
    "don't don’t DON'T abc'abc''def ’abc abc’",
    "𠀀𪚥𠮷 中文",
    "😀😃😄 👨‍👩‍👧 🌍",
    "İSTANBUL straße ﬁle café naïve カタカナ 한국어",
    "，。！？；：“”‘’（）【】、…—\t ",
    "中文\nEnglish\n中文 English\n\n",
    "   \t  \n",
    "a\rb\nc\r\nd\ve\ff\x1cg\x1dh\x1ei\x85j\u2028k\u2029l",
    "x" * 20_000,
    ("混合文本 English " * 3000) + "\n收尾行",
]

FREQUENCY_PARITY_CASES = [
    "",
    "   \t\n",
    "Hello hello HELLO world world!",
    "Hi中，HELLO hello hi! 中hello 123🙂",
    "中文，中文 English english 中文。",
    "don't don’t don't DON’T",
    "İSTANBUL straße ﬁle café naïve カタカナ 한국어 😀",
    "😀😀😃",
    "b a c b a",
    "word-000000 word123 123abc abc",
    "a\nb\r\nc\vd\fe\x1cf\x1dg\x1eh\x85i\u2028j\u2029k",
    "𠀀𪚥 𠀀 中文",
    "中文标点，。！？" * 50,
    "AAA aaa Aaa",
    "’quotes’ 'apostrophe' don’t",
    "alpha beta gamma alpha delta beta",
]


class RealNativeParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for key in (
            "TOOLBOX_NO_NATIVE", "TOOLBOX_NATIVE_BIN", "TOOLBOX_NATIVE_TIMEOUT",
            "TOOLBOX_NATIVE_RESTART",
        ):
            os.environ.pop(key, None)
        _native.reset_for_tests()
        cls.binary = _native.find_binary()
        if cls.binary is None:
            raise unittest.SkipTest("toolbox-native gnu binary not built; fake bridge tests still ran")
        cls.registry = build_registry()
        cls._patches = [
            mock.patch.object(diff_mod, "NATIVE_MIN_TOTAL_CHARS", 0),
            mock.patch.object(diff_mod, "NATIVE_MIN_LCS_CELLS", 0),
            mock.patch.object(vm_mod, "NATIVE_MIN_STEPS", 0),
            mock.patch.object(vm_mod, "NATIVE_MIN_PROGRAM_CHARS", 0),
            mock.patch.object(stats_mod, "NATIVE_MIN_CHARS", 0),
            mock.patch.object(freq_mod, "NATIVE_MIN_CHARS", 0),
        ]
        for patcher in cls._patches:
            patcher.start()

    @classmethod
    def tearDownClass(cls):
        for patcher in cls._patches:
            patcher.stop()
        _native.reset_for_tests()

    def setUp(self):
        _native.reset_for_tests()
        _native.enable()

    def tearDown(self):
        _native.reset_for_tests()

    def _run(self, tool, params, lang, native):
        if native:
            _native.reset_for_tests()
            _native.enable()
        else:
            _native.disable("parity-python")
        try:
            return self.registry.run(tool, params, lang)
        finally:
            _native.shutdown()

    def test_version_output(self):
        version = _native.version()
        self.assertIsNotNone(version)
        self.assertTrue(version.startswith("toolbox-native 0.1.0"), version)
        self.assertIn("rustc 1.", version)
        # 真实二进制按当前 host target 构建（Windows gnu / Linux gnu / macOS darwin），
        # 版本串报告的 triple 必须属于本平台候选集合，不能硬编码 Windows triple。
        reported_triple = version.rsplit("target ", 1)[-1].strip()
        self.assertIn(reported_triple, _native._triples(), version)

    def test_diff_parity_full_dicts_bilingual(self):
        for index, (old, new) in enumerate(DIFF_PARITY_CASES):
            for lang in ("zh-CN", "en"):
                with self.subTest(case=index, lang=lang, old_len=len(old)):
                    params = {"old": old, "new": new}
                    python_result = self._run("text.diff", params, lang, False)
                    native_result = self._run("text.diff", params, lang, True)
                    self.assertEqual(native_result, python_result)

    def test_vm_parity_full_dicts_bilingual(self):
        for index, (program, step_limit) in enumerate(VM_PARITY_CASES):
            for lang in ("zh-CN", "en"):
                with self.subTest(case=index, lang=lang, step_limit=step_limit,
                                  program_len=len(program)):
                    params = {"program": program, "step_limit": step_limit}
                    python_result = self._run("interpreter.stack_vm", params, lang, False)
                    native_result = self._run("interpreter.stack_vm", params, lang, True)
                    self.assertEqual(native_result, python_result)

    def test_stats_parity_full_dicts_bilingual(self):
        for index, text in enumerate(STATS_PARITY_CASES):
            for lang in ("zh-CN", "en"):
                with self.subTest(case=index, lang=lang, chars=len(text)):
                    params = {"text": text}
                    python_result = self._run("text.stats", params, lang, False)
                    native_result = self._run("text.stats", params, lang, True)
                    self.assertEqual(native_result, python_result)

    def test_frequency_parity_full_dicts_bilingual(self):
        for index, text in enumerate(FREQUENCY_PARITY_CASES):
            for case_sensitive in (False, True):
                for lang in ("zh-CN", "en"):
                    with self.subTest(case=index, case_sensitive=case_sensitive,
                                      lang=lang, chars=len(text)):
                        params = {"text": text, "case_sensitive": case_sensitive}
                        python_result = self._run("text.frequency", params, lang, False)
                        native_result = self._run("text.frequency", params, lang, True)
                        # 完整信封相等（dict 比较覆盖 data 全部键与计数）。
                        self.assertEqual(native_result, python_result)
                        # most_common 的对象键顺序（计数降序 + 同计数首次出现序）也锁定。
                        self.assertEqual(
                            list(native_result["data"].keys()),
                            list(python_result["data"].keys()),
                        )

    def test_frequency_wide_vocabulary_parity(self):
        # 约 15 万不同纯字母 token（数字/连字符不是本分词器的词字符），
        # 前 5 万重复一次制造计数差异；响应 JSON 约 1.5–2 MB 量级。
        def base26(number: int, width: int = 5) -> str:
            chars = []
            for _ in range(width):
                chars.append(chr(97 + number % 26))
                number //= 26
            return "".join(reversed(chars))

        tokens = [f"w{base26(index)}" for index in range(150_000)]
        text = " ".join(tokens + tokens[:50_000])
        self.assertGreater(len(text), 1_000_000)
        for case_sensitive in (False, True):
            params = {"text": text, "case_sensitive": case_sensitive}
            python_result = self._run("text.frequency", params, "zh-CN", False)
            native_result = self._run("text.frequency", params, "zh-CN", True)
            self.assertEqual(native_result, python_result)
            self.assertEqual(
                list(native_result["data"].keys()),
                list(python_result["data"].keys()),
            )
            self.assertEqual(len(native_result["data"]), 150_000)

    def test_frequency_drift_codepoints_direct_sidecar_parity(self):
        # 绕过 Python 小写能力门控直连真实 sidecar：75 个 Unicode 版本漂移码点
        # 必须同样被分词器丢弃（Rust 不做任何特殊大小写映射也不会产生差异键）。
        drift = "".join(
            chr(cp)
            for low, high in freq_mod._NATIVE_LOWER_RISK_RANGES  # noqa: SLF001
            for cp in range(low, high + 1)
        )
        self.assertEqual(len(drift), 75)
        for case_sensitive in (False, True):
            text = "aa " + drift + " bb 中文"
            response = _native.call(
                "text.frequency",
                {"text": text, "case_sensitive": case_sensitive},
            )
            self.assertIsNotNone(response)
            self.assertTrue(response["ok"], response)
            expected = freq_mod._run_python(
                text=text, case_sensitive=case_sensitive
            )
            self.assertEqual(response["data"], expected["data"])

    def test_mixed_unicode_drop_set_full_envelope_parity(self):
        # 编排者补充语义的显式证明：单一输入同时包含 İ(U+0130)、ß(U+00DF)、
        # é(U+00E9)、汉字、emoji、日文假名（片假名+平假名）以及两种撇号。
        # 分词器在 lower 之前就把所有「非 ASCII 且非汉字」候选丢弃，因此：
        # - İ/ß/é/emoji/假名都不会成为词或进入 lower 映射，Rust 仅做 ASCII
        #   小写即可与 Python 完整信封一致（无需全量 Unicode 映射表）；
        # - ß 被丢弃后 straße 拆成 stra + e，café 变成 caf，İstanbul 变成 stabul；
        # - 汉字单字成词；ASCII 撇号 U+0027 与弯撇号 U+2019 都可留在词中，
        #   且 don't 与 don’t 是两个不同的键。
        text = (
            "İstanbul straße café 中文测试 😀🎉 カタカナ ひらがな "
            "Hello don't don’t"
        )
        # 先锁定六类字符确实都在输入里，防止语料被误改后测试空转。
        for ch in ("İ", "ß", "é", "中", "😀", "カ", "ひ"):
            self.assertIn(ch, text)
        self.assertEqual(len(text), 56)

        expected_stats = {
            "characters": 56,          # 码点长度，含被丢弃的 İ/ß/é/emoji/假名
            "words": 11,              # 4 汉字 + 7 ASCII 词
            "lines": 1,
            "chinese_characters": 4,
            "chinese_words": 4,
            "chinese_lines": 1,
            "english_characters": 28,  # 撇号不计 isalpha
            "english_words": 7,
            "english_lines": 1,
        }
        # 计数均为 1，键序即首次出现顺序（most_common 稳定排序）。
        expected_freq_low = {
            "stanbul": 1, "stra": 1, "e": 1, "caf": 1,
            "中": 1, "文": 1, "测": 1, "试": 1,
            "hello": 1, "don't": 1, "don’t": 1,
        }
        expected_freq_cs = {
            "stanbul": 1, "stra": 1, "e": 1, "caf": 1,
            "中": 1, "文": 1, "测": 1, "试": 1,
            "Hello": 1, "don't": 1, "don’t": 1,
        }
        dropped = ("İ", "ß", "é", "😀", "🎉", "カ", "タ", "ナ",
                   "ひ", "ら", "が", "な")

        for lang in ("zh-CN", "en"):
            with self.subTest(lang=lang, tool="text.stats"):
                py_stats = self._run("text.stats", {"text": text}, lang, False)
                nat_stats = self._run("text.stats", {"text": text}, lang, True)
                # 完整信封（ok/data，含双语 message 与固定 9 键顺序）相等。
                self.assertEqual(nat_stats, py_stats)
                self.assertTrue(nat_stats["ok"])
                self.assertEqual(nat_stats["data"], expected_stats)
                self.assertEqual(list(nat_stats["data"].keys()),
                                 list(expected_stats.keys()))

            for case_sensitive, expected_freq in (
                (False, expected_freq_low),
                (True, expected_freq_cs),
            ):
                with self.subTest(lang=lang, tool="text.frequency",
                                  case_sensitive=case_sensitive):
                    params = {"text": text, "case_sensitive": case_sensitive}
                    py_freq = self._run("text.frequency", params, lang, False)
                    nat_freq = self._run("text.frequency", params, lang, True)
                    self.assertEqual(nat_freq, py_freq)
                    self.assertTrue(nat_freq["ok"])
                    self.assertEqual(nat_freq["data"], expected_freq)
                    # 对象键顺序与 Python most_common 首次出现序一致。
                    self.assertEqual(list(nat_freq["data"].keys()),
                                     list(expected_freq.keys()))
                    for dropped_ch in dropped:
                        self.assertNotIn(dropped_ch, nat_freq["data"])

    def test_frequency_lower_gate_fallback_through_registry(self):
        # 含差异码点的大文本：生产门控保守回退 Python，注册表结果仍与权威一致。
        risk = "".join(
            chr(cp)
            for low, high in freq_mod._NATIVE_LOWER_RISK_RANGES  # noqa: SLF001
            for cp in range(low, high + 1)
        )
        text = ("hello 中文 " * 2000) + risk
        params = {"text": text, "case_sensitive": False}
        python_result = self._run("text.frequency", params, "zh-CN", False)
        native_result = self._run("text.frequency", params, "zh-CN", True)
        self.assertEqual(native_result, python_result)
        self.assertTrue(native_result["ok"])

    def test_lone_surrogate_falls_back_to_python(self):
        # 孤立代理无法编码为 UTF-8 请求行：桥接编码期异常必须被工具层吞掉并回退。
        for tool, params in (
            ("text.stats", {"text": "abc\ud800中文"}),
            ("text.frequency",
             {"text": "abc\ud800中文", "case_sensitive": False}),
        ):
            with self.subTest(tool=tool):
                python_result = self._run(tool, params, "zh-CN", False)
                native_result = self._run(tool, params, "zh-CN", True)
                self.assertEqual(native_result, python_result)
                self.assertTrue(native_result["ok"])

    def test_stats_frequency_missing_text_error_envelope(self):
        # 防御性协议错误（Python 绑定层正常不会发出）：code 信封与其他工具一致。
        for tool in ("text.stats", "text.frequency"):
            response = _native.call(tool, {})
            self.assertIsNotNone(response)
            self.assertFalse(response["ok"])
            self.assertEqual(response["error"]["code"], "invalid_text")

    def test_real_sidecar_bad_line_then_continues(self):
        proc = subprocess.Popen(
            [str(self.binary)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", bufsize=1, shell=False,
        )
        lines: "queue.Queue[str | None]" = queue.Queue()

        def reader():
            try:
                for line in proc.stdout:
                    lines.put(line)
            finally:
                lines.put(None)

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        try:
            proc.stdin.write("{broken\n")
            proc.stdin.flush()
            first = json.loads(lines.get(timeout=10))
            self.assertFalse(first["ok"])
            self.assertIsNone(first["id"])
            self.assertEqual(first["error"]["code"], "invalid_request")

            proc.stdin.write(json.dumps({
                "id": "after-bad", "tool": "text.diff",
                "params": {"old": "a", "new": "a"},
            }) + "\n")
            proc.stdin.flush()
            second = json.loads(lines.get(timeout=10))
            self.assertTrue(second["ok"], second)
            self.assertEqual(second["id"], "after-bad")
            self.assertEqual(second["data"], [{"op": "unchanged", "text": "a"}])
            self.assertIsNone(proc.poll())
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def test_unknown_tool_structured_error(self):
        proc = subprocess.Popen(
            [str(self.binary)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", bufsize=1, shell=False,
        )
        try:
            proc.stdin.write(json.dumps({"id": "u1", "tool": "nope.tool", "params": {}}) + "\n")
            proc.stdin.flush()
            line = proc.stdout.readline()
            response = json.loads(line)
            self.assertFalse(response["ok"])
            self.assertEqual(response["id"], "u1")
            self.assertEqual(response["error"]["code"], "unknown_tool")
        finally:
            proc.terminate()
            proc.wait(timeout=3)


class RealSidecarStreamingTests(unittest.TestCase):
    """直接驱动真实二进制，覆盖 stdin 分块/合并写入的流式边界。

    Python 桥严格停等（一个请求一个响应），不会合并写多行；这些用例锁定
    sidecar 作为独立 JSON Lines 进程的健壮性，防止「同一 read 块含多行时
    丢弃首个换行之后字节」的回归。
    """

    @classmethod
    def setUpClass(cls):
        _native.reset_for_tests()
        cls.binary = _native.find_binary()
        if cls.binary is None:
            raise unittest.SkipTest("toolbox-native gnu binary not built; streaming tests skipped")

    @classmethod
    def tearDownClass(cls):
        _native.reset_for_tests()

    def _spawn(self):
        proc = subprocess.Popen(
            [str(self.binary)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
            shell=False,
        )
        lines: "queue.Queue[bytes | None]" = queue.Queue()

        def reader():
            try:
                while True:
                    raw = proc.stdout.readline()
                    if not raw:
                        break
                    lines.put(raw)
            finally:
                lines.put(None)

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        return proc, lines

    @staticmethod
    def _request(request_id: str, tool: str, params: dict) -> bytes:
        return (json.dumps({"id": request_id, "tool": tool, "params": params},
                           ensure_ascii=False) + "\n").encode("utf-8")

    def _read_json(self, lines: "queue.Queue[bytes | None]", timeout: float = 20.0):
        raw = lines.get(timeout=timeout)
        if raw is None:
            self.fail("sidecar closed stdout before a response line")
        return json.loads(raw.decode("utf-8"))

    def _terminate(self, proc):
        # 先关 stdin 让 sidecar 读到 EOF 优雅退出；超时再 terminate/kill，并关闭管道。
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)
        for stream in (proc.stdout, proc.stderr):
            try:
                if stream is not None:
                    stream.close()
            except OSError:
                pass

    def test_coalesced_pipelined_lines_all_answered(self):
        proc, lines = self._spawn()
        try:
            payload = (
                self._request("c1", "text.diff", {"old": "a", "new": "b"})
                + self._request("c2", "text.diff", {"old": "x", "new": "x"})
            )
            # 两次 write 合并为一次写入，OS 可能在同一个 read 块中交付两行。
            proc.stdin.write(payload)
            proc.stdin.flush()
            first = self._read_json(lines)
            second = self._read_json(lines)
            self.assertEqual(first["id"], "c1")
            self.assertTrue(first["ok"], first)
            self.assertEqual(second["id"], "c2")
            self.assertTrue(second["ok"], second)

            proc.stdin.write(self._request("c3", "text.diff", {"old": "m", "new": "m"}))
            proc.stdin.flush()
            third = self._read_json(lines)
            self.assertEqual(third["id"], "c3")
            self.assertTrue(third["ok"], third)
            self.assertIsNone(proc.poll())
        finally:
            self._terminate(proc)

    def test_line_split_across_writes(self):
        proc, lines = self._spawn()
        try:
            payload = self._request("s1", "text.diff", {"old": "ab", "new": "ac"})
            cut = len(payload) // 2
            proc.stdin.write(payload[:cut])
            proc.stdin.flush()
            time.sleep(0.2)
            proc.stdin.write(payload[cut:])
            proc.stdin.flush()
            response = self._read_json(lines)
            self.assertEqual(response["id"], "s1")
            self.assertTrue(response["ok"], response)
            self.assertEqual(
                response["data"],
                [
                    {"op": "deleted", "text": "ab"},
                    {"op": "added", "text": "ac"},
                ],
            )
        finally:
            self._terminate(proc)

    def test_oversized_line_does_not_swallow_following_line(self):
        proc, lines = self._spawn()
        try:
            # 略大于 16 MiB 的非法/超长行（无需合法 JSON，读取器在解析前拦截），
            # 紧随其后在同一次写入中放一个合法请求。
            big = (
                b'{"id":"big","tool":"text.diff","params":{"old":"'
                + b"a" * (16 * 1024 * 1024)
                + b'"}}\n'
            )
            small = self._request("after-big", "text.diff", {"old": "a", "new": "a"})
            proc.stdin.write(big + small)
            proc.stdin.flush()

            oversized = self._read_json(lines, timeout=40.0)
            self.assertFalse(oversized["ok"])
            self.assertIsNone(oversized["id"])
            self.assertEqual(oversized["error"]["code"], "request_too_large")

            following = self._read_json(lines)
            self.assertEqual(following["id"], "after-big")
            self.assertTrue(following["ok"], following)
        finally:
            self._terminate(proc)

    def test_instruction_limit_error_has_no_field_and_step_limit_keeps_field(self):
        proc, lines = self._spawn()
        try:
            # 65,537 条 halt → 第 65,537 条触发 vm_instruction_limit；
            # Python 权威实现该错误不携带 field，Rust 必须保持一致。
            program = "halt\n" * 65_537
            proc.stdin.write(self._request(
                "il", "interpreter.stack_vm",
                {"program": program, "step_limit": 10_000_000},
            ))
            proc.stdin.flush()
            limited = self._read_json(lines)
            self.assertFalse(limited["ok"])
            self.assertEqual(limited["error"]["code"], "vm_instruction_limit")
            self.assertNotIn("field", limited["error"])

            # 正对照：step_limit 错误仍携带上限值作为 field。
            proc.stdin.write(self._request(
                "sl", "interpreter.stack_vm",
                {"program": "loop: jmp loop", "step_limit": 1},
            ))
            proc.stdin.flush()
            step = self._read_json(lines)
            self.assertFalse(step["ok"])
            self.assertEqual(step["error"]["code"], "interpreter_step_limit")
            self.assertEqual(step["error"].get("field"), "1")
        finally:
            self._terminate(proc)


if __name__ == "__main__":
    unittest.main()
