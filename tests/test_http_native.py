"""Rust 试点波 HTTP 层：/api/run 试点工具在禁用/启用 native 下结果一致，
/api/tools 契约（59 项、无 native 字段）与安全头不变。

服务一律绑定 127.0.0.1 高端口（port=0），不使用 8847（8847 仅人工冒烟）。
"""

from __future__ import annotations

import json
import os
import random
import threading
import unittest
from http.client import HTTPConnection
from unittest import mock

from toolbox.tools import _native, build_registry
from toolbox.tools.text import frequency as freq_mod
from toolbox.tools.text import stats as stats_mod
from toolbox.web.server import ToolboxServer

CSP = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"

# 前缀主导型：字符数过 16 KiB 但中段 cells=0，生产门控下走 Python（不得报错）。
PREFIX_DIFF_OLD = ("重复行内容 alpha beta\n" * 900)
PREFIX_DIFF_NEW = ("重复行内容 alpha beta\n" * 880) + "新增的一行\n"


def _hard_diff_pair() -> tuple[str, str]:
    """混合词表 + 增删改：过字符门与中段 cells 门，启用态应真正过桥。"""
    rng = random.Random(20261228)
    pool = [f"line-{i:04d}-alpha-beta-gamma-delta" for i in range(48)]
    old_lines = [rng.choice(pool) for _ in range(700)]
    new_lines = list(old_lines)
    for _ in range(105):
        op = rng.random()
        if op < 0.4 and new_lines:
            new_lines.pop(rng.randrange(len(new_lines)))
        elif op < 0.7:
            new_lines.insert(rng.randrange(len(new_lines) + 1), rng.choice(pool))
        elif new_lines:
            new_lines[rng.randrange(len(new_lines))] = rng.choice(pool)
    return "\n".join(old_lines), "\n".join(new_lines)


DIFF_OLD, DIFF_NEW = _hard_diff_pair()
VM_OK_PROGRAM = (
    "push 120000\n"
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
VM_ERROR_PROGRAM = "again: jmp again"

# 超过 16384 码点的中英混合文本：启用态生产门控应真正过桥，禁用态走 Python。
STATS_HTTP_LARGE = ("中文 English don't, world! 统计 " * 800)
FREQ_HTTP_LARGE = ("Hello 中文 hello world 词频 " * 800)
# Unicode 边界：İ/ß/ﬁ 等被分词器丢弃，emoji/假名/换行边界一并覆盖。
STATS_HTTP_EDGE = (
    "İSTANBUL straße ﬁle café naïve カタカナ 😀\n"
    "中文统计，English don’t!\r\n第二行\v第三行\x1c第四行\u2028第五行"
) * 400
FREQ_HTTP_EDGE = (
    "İSTANBUL straße ﬁle café naïve カタカナ 한국어 😀 中文 hello\n"
) * 400
# 含 75 个 lower 版本漂移码点之一：生产能力门控保守回退 Python（HTTP 仍须一致）。
FREQ_HTTP_RISK = ("hello 中文 world " * 2000) + chr(0x1C89)


def _start_server():
    registry = build_registry()
    server = ToolboxServer(registry)
    thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    return registry, server, thread


def _stop_server(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


class _HttpNativeMixin:
    native_enabled = False

    @classmethod
    def setUpClass(cls):
        for key in (
            "TOOLBOX_NO_NATIVE", "TOOLBOX_NATIVE_BIN", "TOOLBOX_NATIVE_TIMEOUT",
            "TOOLBOX_NATIVE_RESTART",
        ):
            os.environ.pop(key, None)
        _native.reset_for_tests()
        if cls.native_enabled:
            _native.enable()
            if _native.find_binary() is None:
                raise unittest.SkipTest("toolbox-native binary not built")
        else:
            _native.disable("http-test-no-native")
        cls.registry, cls.server, cls.thread = _start_server()

    @classmethod
    def tearDownClass(cls):
        _stop_server(cls.server, cls.thread)
        _native.reset_for_tests()
        _native.enable()

    def request(self, method, path, payload=None, lang="zh-CN"):
        connection = HTTPConnection(*self.server.server_address, timeout=15)
        headers = {}
        body = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if lang:
            headers["Accept-Language"] = lang
        try:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            raw = response.read()
            return response.status, dict(response.getheaders()), raw
        finally:
            connection.close()

    def run_tool(self, tool, args, lang="zh-CN"):
        status, headers, raw = self.request(
            "POST", f"/api/run?lang={lang}", {"tool": tool, "args": args}, lang
        )
        return status, headers, json.loads(raw.decode("utf-8"))

    def assert_security_headers(self, headers):
        self.assertEqual(headers.get("Content-Security-Policy"), CSP)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(headers.get("Referrer-Policy"), "no-referrer")
        self.assertEqual(headers.get("Cache-Control"), "no-store")

    def test_api_tools_contract_unchanged(self):
        status, headers, raw = self.request("GET", "/api/tools?lang=en")
        self.assertEqual(status, 200)
        self.assert_security_headers(headers)
        tools = json.loads(raw.decode("utf-8"))
        self.assertIsInstance(tools, list)
        self.assertEqual(len(tools), 59)
        expected_keys = {"id", "group", "group_name", "name", "params", "name_zh", "name_en"}
        for tool in tools:
            self.assertEqual(set(tool), expected_keys, tool["id"])
            self.assertNotIn("native", json.dumps(tool).lower())

    def test_diff_success_and_binding_error(self):
        status, headers, payload = self.run_tool("text.diff", {"old": DIFF_OLD, "new": DIFF_NEW})
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["ok"], payload)
        self.assert_security_headers(headers)
        self.assertGreater(len(payload["result"]), 0)

        status, _, error_payload = self.run_tool("text.diff", {"old": 123, "new": "x"})
        self.assertEqual(status, 400)
        self.assertFalse(error_payload["ok"])
        self.assertEqual(error_payload["error"]["code"], "invalid_text")

    def test_stack_vm_success_and_step_error(self):
        status, headers, payload = self.run_tool(
            "interpreter.stack_vm",
            {"program": VM_OK_PROGRAM, "step_limit": 10_000_000},
        )
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["ok"], payload)
        self.assert_security_headers(headers)
        self.assertGreater(payload["result"]["steps"], 100_000)

        status, _, error_payload = self.run_tool(
            "interpreter.stack_vm",
            {"program": VM_ERROR_PROGRAM, "step_limit": 150_000},
        )
        self.assertEqual(status, 400)
        self.assertFalse(error_payload["ok"])
        self.assertEqual(error_payload["error"]["code"], "interpreter_step_limit")
        self.assertIn("150000", error_payload["error"]["message"])

    def test_small_vm_program_works(self):
        program = (
            "push 1\n"
            "loop:\n"
            "dup\n"
            "print\n"
            "dup\n"
            "push 5\n"
            "sub\n"
            "jz done\n"
            "push 1\n"
            "add\n"
            "jmp loop\n"
            "done:\n"
            "pop\n"
            "halt\n"
        )
        status, _, payload = self.run_tool(
            "interpreter.stack_vm", {"program": program, "step_limit": 45}
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["result"]["output"], "1\n2\n3\n4\n5\n")

    def test_stats_and_frequency_over_http(self):
        # 大文本（启用态过桥 / 禁用态 Python）与小文本、Unicode 边界都要 200 且
        # 与进程内权威 Python 实现逐字段一致；本方法在禁用/启用两个类各跑一遍。
        for text in (STATS_HTTP_LARGE, STATS_HTTP_EDGE, "短文本 中文\nEnglish"):
            with self.subTest(tool="text.stats", chars=len(text)):
                status, headers, payload = self.run_tool("text.stats", {"text": text})
                self.assertEqual(status, 200, payload)
                self.assertTrue(payload["ok"], payload)
                self.assert_security_headers(headers)
                self.assertEqual(
                    payload["result"], stats_mod._run_python(text=text)["data"]
                )

        for text in (FREQ_HTTP_LARGE, FREQ_HTTP_EDGE, "Hello 中文 hello"):
            for case_sensitive in (False, True):
                with self.subTest(tool="text.frequency", chars=len(text),
                                  case_sensitive=case_sensitive):
                    status, _, payload = self.run_tool(
                        "text.frequency",
                        {"text": text, "case_sensitive": case_sensitive},
                    )
                    self.assertEqual(status, 200, payload)
                    self.assertTrue(payload["ok"], payload)
                    self.assertEqual(
                        payload["result"],
                        freq_mod._run_python(
                            text=text, case_sensitive=case_sensitive
                        )["data"],
                    )


class NativeDisabledHttpTests(_HttpNativeMixin, unittest.TestCase):
    native_enabled = False


class NativeEnabledHttpTests(_HttpNativeMixin, unittest.TestCase):
    native_enabled = True

    def test_native_matches_python_authority_over_http(self):
        # 与禁用态/注册表权威结果逐字对比（含双语 message）。
        cases = [
            ("text.diff", {"old": DIFF_OLD, "new": DIFF_NEW}),
            ("text.diff", {"old": PREFIX_DIFF_OLD, "new": PREFIX_DIFF_NEW}),
            ("text.diff", {"old": 123, "new": "x"}),
            ("text.stats", {"text": STATS_HTTP_LARGE}),
            ("text.stats", {"text": STATS_HTTP_EDGE}),
            ("text.frequency",
             {"text": FREQ_HTTP_LARGE, "case_sensitive": False}),
            ("text.frequency",
             {"text": FREQ_HTTP_LARGE, "case_sensitive": True}),
            ("text.frequency",
             {"text": FREQ_HTTP_EDGE, "case_sensitive": False}),
            # 含 lower 差异码点：生产门控回退 Python，HTTP 信封仍须与权威一致。
            ("text.frequency",
             {"text": FREQ_HTTP_RISK, "case_sensitive": False}),
            ("interpreter.stack_vm",
             {"program": VM_OK_PROGRAM, "step_limit": 10_000_000}),
            ("interpreter.stack_vm",
             {"program": VM_ERROR_PROGRAM, "step_limit": 150_000}),
        ]
        for lang in ("zh-CN", "en"):
            for tool, args in cases:
                with self.subTest(tool=tool, lang=lang):
                    # 权威期望必须来自 Python：临时关闭桥，避免注册表调用也走 native。
                    _native.disable("authority")
                    try:
                        authority = self.registry.run(tool, args, lang)
                    finally:
                        _native.reset_for_tests()
                        _native.enable()
                    status, _, payload = self.run_tool(tool, args, lang)
                    if authority["ok"]:
                        self.assertEqual(status, 200)
                        self.assertEqual(payload, {"ok": True, "result": authority["data"]})
                    else:
                        self.assertEqual(status, 400)
                        self.assertEqual(payload, authority)

    def test_toolbox_no_native_env_disables_over_http(self):
        # TOOLBOX_NO_NATIVE=1 与 CLI --no-native 等价：服务线程实时读取环境变量，
        # 两工具在禁用态下的 HTTP 结果必须与权威 Python 一致。
        text = "中文 English hello world " * 1000
        self.assertGreaterEqual(len(text), 16384)
        with mock.patch.dict(os.environ, {"TOOLBOX_NO_NATIVE": "1"}):
            _native.reset_for_tests()
            self.assertFalse(_native.is_enabled())
            status, _, payload = self.run_tool("text.stats", {"text": text})
            self.assertEqual(status, 200, payload)
            self.assertEqual(
                payload["result"], stats_mod._run_python(text=text)["data"]
            )
            status, _, payload = self.run_tool(
                "text.frequency", {"text": text, "case_sensitive": False}
            )
            self.assertEqual(status, 200, payload)
            self.assertEqual(
                payload["result"],
                freq_mod._run_python(text=text, case_sensitive=False)["data"],
            )
        _native.reset_for_tests()
        _native.enable()


if __name__ == "__main__":
    unittest.main()
