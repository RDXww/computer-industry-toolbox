import base64
import json
import shutil
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from toolbox.tools import build_registry
from toolbox.web.server import ToolboxServer


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def make_jwt(payload: dict, signature: str = "sig") -> str:
    header = b64url(json.dumps({"alg": "HS256"}, separators=(",", ":")).encode("utf-8"))
    body = b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    return f"{header}.{body}.{signature}"


class NewToolsHttpTests(unittest.TestCase):
    """F-N6：7 个新工具的 /api/run 端到端回归（信封/状态码/Content-Type/Content-Language）。"""

    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()
        cls.server = ToolboxServer(cls.registry)
        cls.thread = threading.Thread(target=cls.server.serve_forever, args=(0.01,))
        cls.thread.start()
        cls.tmp = Path(tempfile.mkdtemp(prefix="toolbox-http-compare-"))
        cls.sub = cls.tmp / "中文 空格 目录"
        cls.sub.mkdir(parents=True)
        cls.file_a = cls.sub / "a 文件.bin"
        cls.file_b = cls.sub / "b 文件.bin"
        cls.file_a.write_bytes(b"same content \xe4\xb8\xad\xe6\x96\x87")
        cls.file_b.write_bytes(b"same content \xe4\xb8\xad\xe6\x96\x87")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def post(self, payload, raw_body=None):
        connection = HTTPConnection(*self.server.server_address, timeout=5)
        body = raw_body if raw_body is not None else json.dumps(
            payload, ensure_ascii=False
        ).encode("utf-8")
        try:
            connection.request(
                "POST",
                "/api/run",
                body,
                {"Content-Type": "application/json", "Accept-Language": "zh-CN"},
            )
            response = connection.getresponse()
            data = response.read()
            headers = {key: value for key, value in response.getheaders()}
            return response.status, headers, data
        finally:
            connection.close()

    def assert_envelope(self, status, headers, raw, ok, expected_status=None):
        self.assertEqual(
            headers.get("Content-Type", "").split(";")[0].strip(),
            "application/json",
            headers,
        )
        self.assertEqual(headers.get("Content-Language"), "zh-CN")
        self.assertEqual(
            status, expected_status if expected_status is not None else (200 if ok else 400),
            raw[:300],
        )
        body = json.loads(raw.decode("utf-8"))
        if ok:
            self.assertEqual(set(body.keys()), {"ok", "result"})
            self.assertIs(body["ok"], True)
            return body["result"]
        self.assertEqual(set(body.keys()), {"ok", "error"})
        self.assertIs(body["ok"], False)
        self.assertEqual(set(body["error"].keys()), {"code", "message"})
        self.assertTrue(body["error"]["message"])
        return body["error"]

    def run_ok(self, tool, args):
        status, headers, raw = self.post({"tool": tool, "args": args})
        return self.assert_envelope(status, headers, raw, True)

    def run_error(self, tool, args, code, status=400):
        status_code, headers, raw = self.post({"tool": tool, "args": args})
        error = self.assert_envelope(status_code, headers, raw, False, status)
        self.assertEqual(error["code"], code, raw[:300])
        return error

    def test_base64url_success_and_error(self):
        result = self.run_ok("encoding.base64url", {"text": "中文"})
        self.assertEqual(result, "5Lit5paH")
        self.run_error("encoding.base64url", {"text": "!!!", "mode": "decode"}, "invalid_base64url")

    def test_jwt_success_and_overflow_floats_are_400_not_500(self):
        token = make_jwt({"sub": "abc", "exp": 1999999999})
        result = self.run_ok("encoding.jwt", {"token": token})
        self.assertEqual(result["payload"]["sub"], "abc")
        self.assertEqual(result["signature"], "sig")
        self.run_error("encoding.jwt", {"token": "a.b"}, "invalid_jwt")
        # F-M1：手工拼原始 JSON 文本，禁止 json.dumps（那会写 Infinity 字面量）。
        header_segment = b64url(b'{"alg":"none"}')
        for raw_payload in (
            b'{"exp":1e400}',
            b'{"x":1e400}',
            b"[1e309]",
            b'{"exp":-1e400}',
        ):
            with self.subTest(raw_payload=raw_payload):
                overflow_token = f"{header_segment}.{b64url(raw_payload)}.sig"
                status, headers, raw = self.post(
                    {"tool": "encoding.jwt", "args": {"token": overflow_token}}
                )
                error = self.assert_envelope(status, headers, raw, False, 400)
                self.assertEqual(error["code"], "invalid_jwt_json")
                self.assertNotEqual(status, 500)
                self.assertNotEqual(error["code"], "invalid_result")

    def test_network_url_success_and_bad_percent_400(self):
        result = self.run_ok(
            "network.url", {"url": "https://example.com/a%20b?x=%E4%B8%AD"}
        )
        self.assertEqual(result["path_decoded"], "/a b")
        self.assertEqual(result["query_params"], [{"key": "x", "value": "中"}])
        self.run_error("network.url", {"url": "http://example.com/%zz"}, "invalid_url")
        self.run_error("network.url", {"url": "http://example.com/%E4"}, "invalid_url")

    def test_bytes_success_value_and_error(self):
        result = self.run_ok(
            "numeric.bytes",
            {"value": "1.5", "from_unit": "MiB", "to_unit": "B"},
        )
        self.assertEqual(result["result"], "1572864")
        self.run_error(
            "numeric.bytes",
            {"value": "-1", "from_unit": "B", "to_unit": "KiB"},
            "negative_number",
        )

    def test_date_diff_raw_body_keeps_utc_offset(self):
        # 必须在 json 反序列化之前对原始响应文本断言 +00:00（禁止经 datetime 往返）。
        payload = {
            "tool": "time.date_diff",
            "args": {
                "start": "2026-12-27T10:00:00+00:00",
                "end": "2026-12-27T12:30:00+00:00",
                "timezone": "UTC",
            },
        }
        status, headers, raw = self.post(payload)
        self.assertEqual(status, 200, raw[:300])
        self.assertEqual(headers["Content-Language"], "zh-CN")
        raw_text = raw.decode("utf-8")
        self.assertIn("+00:00", raw_text)
        self.assertNotIn("+08:00", raw_text)
        body = json.loads(raw_text)
        self.assertTrue(body["ok"])
        self.assertEqual(body["result"]["seconds"], 9000)
        self.run_error(
            "time.date_diff",
            {"start": "not-a-date", "end": "2026-12-27", "timezone": "UTC"},
            "invalid_datetime",
        )

    def test_uuid_success_and_error(self):
        result = self.run_ok(
            "misc.uuid", {"value": "550e8400-e29b-41d4-a716-446655440000"}
        )
        self.assertTrue(result["valid"])
        self.assertEqual(result["version"], 4)
        self.run_error("misc.uuid", {"value": "not-a-uuid"}, "invalid_uuid")

    def test_file_compare_chinese_space_path_over_http(self):
        # F-N5 路径场景经 HTTP 同样可用；错误信封带 field 消息。
        result = self.run_ok(
            "hash.compare",
            {
                "path_a": str(self.file_a),
                "path_b": str(self.file_b),
                "algorithm": "sha256",
            },
        )
        self.assertTrue(result["identical"])
        self.assertIsNone(result["first_difference_offset"])
        missing = self.sub / "不存在 文件.bin"
        self.run_error(
            "hash.compare",
            {"path_a": str(missing), "path_b": str(self.file_b), "algorithm": "sha256"},
            "file_not_found",
        )


if __name__ == "__main__":
    unittest.main()
