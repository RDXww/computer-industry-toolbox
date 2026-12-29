import unittest
from unittest.mock import Mock

from toolbox.core import ParamSpec, ToolRegistry, ToolSpec


def echo(**kwargs):
    return {"ok": True, "data": kwargs}


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.handler = Mock(side_effect=echo)
        spec = ToolSpec(
            id="test.echo",
            group="test",
            name_zh="回显",
            name_en="Echo",
            params=(
                ParamSpec("name", "string", label_zh="姓名", label_en="Name"),
                ParamSpec("count", "int"),
                ParamSpec("enabled", "bool"),
                ParamSpec("text", "text"),
                ParamSpec("mode", "enum", required=False, default="plain", choices=("plain", "rich")),
            ),
            run=self.handler,
        )
        self.registry = ToolRegistry([spec])
        self.inputs = {"name": "Ada", "count": "0", "enabled": "false", "text": "中文\nEN"}

    def test_normal_call(self):
        result = self.registry.run("test.echo", self.inputs)
        expected = {"name": "Ada", "count": 0, "enabled": False, "text": "中文\nEN", "mode": "plain"}
        self.handler.assert_called_once_with(**expected)
        self.assertEqual(result, {"ok": True, "data": expected})
        self.assertIs(type(result["data"]["count"]), int)
        self.assertIs(result["data"]["enabled"], False)

    def test_missing_required_parameter(self):
        del self.inputs["name"]
        for lang, message in (("zh-CN", "缺少必填参数：name。"), ("en", "Missing required parameter: name.")):
            with self.subTest(lang=lang):
                result = self.registry.run("test.echo", self.inputs, lang)
                self.assertEqual(result, {"ok": False, "error": {"code": "required", "message": message}})
        self.handler.assert_not_called()

    def test_tool_exception(self):
        self.handler.side_effect = RuntimeError("private diagnostic details")
        result = self.registry.run("test.echo", self.inputs)
        self.handler.assert_called_once()
        self.assertEqual(result, {
            "ok": False,
            "error": {"code": "internal_error", "message": "工具执行时发生内部错误。"},
        })

    def test_system_exit_is_converged_to_internal_error(self):
        # 锁定契约：registry.run 有意把 SystemExit（含工具内 sys.exit）收敛为
        # internal_error，以保证长驻 HTTP 服务不被工具退出码带走；
        # 库调用方如需直接传播 SystemExit，可调用工具的底层 run()。
        self.handler.side_effect = SystemExit(7)
        result = self.registry.run("test.echo", self.inputs)
        self.handler.assert_called_once()
        self.assertEqual(result, {
            "ok": False,
            "error": {"code": "internal_error", "message": "工具执行时发生内部错误。"},
        })


class SecretParamTests(unittest.TestCase):
    """secret 类型：字符串语义、空格保留、required 空串语义、元数据与 enum 互斥。"""

    def setUp(self):
        self.calls = []

        def capture(**kwargs):
            self.calls.append(kwargs)
            return {"ok": True, "data": kwargs}

        self.registry = ToolRegistry([
            ToolSpec(
                id="test.secret_echo",
                group="test",
                name_zh="密钥回显",
                name_en="Secret echo",
                params=(
                    ParamSpec("password", "secret", label_zh="密码", label_en="Password"),
                    ParamSpec("note", "string", required=False, default=None),
                ),
                run=capture,
            )
        ])

    def test_secret_binds_like_string_and_preserves_spaces(self):
        result = self.registry.run("test.secret_echo", {"password": "  p a s s  "})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["data"]["password"], "  p a s s  ")
        self.assertEqual(self.calls[-1]["password"], "  p a s s  ")

    def test_secret_required_empty_semantics(self):
        for value in (None, ""):
            with self.subTest(value=value):
                result = self.registry.run("test.secret_echo", {"password": value})
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"]["code"], "required")
        # 纯空格是非空字符串：与 string 一致保留，不做 strip。
        result = self.registry.run("test.secret_echo", {"password": "   "})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["data"]["password"], "   ")

    def test_secret_rejects_non_string_with_invalid_text(self):
        result = self.registry.run("test.secret_echo", {"password": 12345})
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["code"], "invalid_text")

    def test_secret_metadata_type_and_label(self):
        for lang, label in (("zh-CN", "密码"), ("en", "Password")):
            with self.subTest(lang=lang):
                meta = self.registry.get("test.secret_echo", lang)
                param = next(item for item in meta["params"] if item["key"] == "password")
                self.assertEqual(param["type"], "secret")
                self.assertEqual(param["label"], label)
                self.assertEqual(param["choices"], [])
                self.assertTrue(param["required"])

    def test_secret_cannot_be_enum(self):
        with self.assertRaises(ValueError):
            ToolRegistry([
                ToolSpec(
                    id="test.bad_secret_enum",
                    group="test",
                    name_zh="坏",
                    name_en="Bad",
                    params=(ParamSpec("p", "secret", choices=("a", "b")),),
                    run=lambda **kwargs: {"ok": True, "data": None},
                )
            ])

