import unittest

from toolbox.tools import build_registry


class UrlParseTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def parse(self, url, lang="zh-CN"):
        result = self.registry.run("network.url", {"url": url}, lang)
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, code, url):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run("network.url", {"url": url}, lang)
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["error"]["code"], code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def test_full_url_with_credentials_query_and_fragment(self):
        data = self.parse(
            "https://user:p%40ss@example.com:8443/a%20b?x=1&x=2&a=&b=hi#frag"
        )
        self.assertEqual(data["scheme"], "https")
        self.assertEqual(data["username"], "user")
        self.assertTrue(data["password_present"])
        self.assertNotIn("p@ss", str(data))
        self.assertNotIn("p%40ss", str(data))
        self.assertEqual(data["hostname"], "example.com")
        self.assertEqual(data["port"], 8443)
        self.assertEqual(data["path"], "/a%20b")
        self.assertEqual(data["path_decoded"], "/a b")
        self.assertEqual(data["query"], "x=1&x=2&a=&b=hi")
        self.assertEqual(data["fragment"], "frag")
        self.assertEqual(data["query_params"], [
            {"key": "x", "value": "1"},
            {"key": "x", "value": "2"},
            {"key": "a", "value": ""},
            {"key": "b", "value": "hi"},
        ])
        self.assertTrue(data["is_https"])

    def test_url_without_port_and_https_flag(self):
        data = self.parse("http://example.com/path")
        self.assertIsNone(data["port"])
        self.assertFalse(data["is_https"])
        self.assertIsNone(data["username"])
        self.assertFalse(data["password_present"])
        self.assertEqual(data["query_params"], [])
        self.assertEqual(data["query"], "")
        self.assertEqual(data["fragment"], "")

    def test_chinese_percent_encoding(self):
        data = self.parse("http://example.com/%E4%B8%AD%E6%96%87?name=%E4%B8%AD%E6%96%87")
        self.assertEqual(data["path"], "/%E4%B8%AD%E6%96%87")
        self.assertEqual(data["path_decoded"], "/中文")
        self.assertEqual(data["query_params"], [{"key": "name", "value": "中文"}])
        # 未编码的原始 Unicode 路径按输入原样保留。
        raw = self.parse("http://example.com/中文")
        self.assertEqual(raw["path"], "/中文")
        self.assertEqual(raw["path_decoded"], "/中文")

    def test_non_host_scheme_without_hostname(self):
        data = self.parse("mailto:user@example.com?subject=hi")
        self.assertEqual(data["scheme"], "mailto")
        self.assertIsNone(data["hostname"])
        self.assertEqual(data["path"], "user@example.com")
        self.assertFalse(data["is_https"])

    def test_invalid_inputs(self):
        for url in ("not-a-url", "http://", "https://", "http://example.com:abc",
                    "http://example.com:99999", "1http://example.com", "http://[::1"):
            with self.subTest(url=url):
                self.assert_error("invalid_url", url)

    def test_invalid_percent_escapes_and_utf8_bytes(self):
        # F-M2 收紧口径：非法转义语法与非法 UTF-8 百分号字节均返回 invalid_url。
        for url in (
            "http://example.com/%zz",
            "http://example.com/a%2",
            "http://example.com/%",
            "http://example.com/%E4",
            "http://example.com/path%E4",
            "http://user%zz@host/",
            "http://example.com/?q=%E4",
            "http://example.com/#%E4",
        ):
            with self.subTest(url=url):
                self.assert_error("invalid_url", url)

    def test_valid_percent_encoding_ipv6_empty_password_and_fragment(self):
        data = self.parse("http://example.com/a%20b/%E4%B8%AD?x=%E4%B8%AD#frag%20ok")
        self.assertEqual(data["path"], "/a%20b/%E4%B8%AD")
        self.assertEqual(data["path_decoded"], "/a b/中")
        self.assertEqual(data["query_params"], [{"key": "x", "value": "中"}])
        # fragment 按原始百分号文本返回，校验通过即可。
        self.assertEqual(data["fragment"], "frag%20ok")
        # 合法 IPv6 字面量与端口。
        ipv6 = self.parse("http://[2001:db8::1]:8080/")
        self.assertEqual(ipv6["hostname"], "2001:db8::1")
        self.assertEqual(ipv6["port"], 8080)
        # 空密码（userinfo 中冒号后为空串）：password_present 为 True（区别于无密码）。
        empty_password = self.parse("http://user:@host/")
        self.assertEqual(empty_password["username"], "user")
        self.assertTrue(empty_password["password_present"])
        # 密码含 @ 与 : 等特殊字符时必须百分号编码；结果只回显布尔，不泄漏明文/编码串。
        special = self.parse("http://user:p%40ss%3Aword@host/")
        self.assertEqual(special["username"], "user")
        self.assertTrue(special["password_present"])
        self.assertNotIn("p%40ss%3Aword", str(special))
        self.assertNotIn("p@ss:word", str(special))

    def test_bilingual_metadata(self):
        for lang in ("zh-CN", "en"):
            tool = self.registry.get("network.url", lang)
            self.assertEqual(tool["group"], "network")
            self.assertEqual([p["key"] for p in tool["params"]], ["url"])
            self.assertTrue(tool["name"])
        zh = self.registry.get("network.url", "zh-CN")
        en = self.registry.get("network.url", "en")
        self.assertNotEqual(zh["name"], en["name"])
        self.assertNotEqual(zh["params"][0]["label"], en["params"][0]["label"])
