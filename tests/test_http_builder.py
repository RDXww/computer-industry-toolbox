"""代码工坊 HTTP 端到端契约测试（真实 ToolboxServer + BuilderService）。

覆盖：页面与静态资源、安全响应头、双语 strings、示例、请求校验（400/413）、
真实构建/运行/产物下载字节一致、路径穿越 404、builder=None 404、非回环监听 403。
"""

import json
import shutil
import socket
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection

from toolbox.builder.compiler import detect_toolchain
from toolbox.builder.project import sample_project
from toolbox.builder.service import BuilderService
from toolbox.tools import build_registry
from toolbox.web.server import BUILDER_MAX_BODY, ToolboxServer

HAS_CXX = detect_toolchain().cxx is not None

BUILDER_ERROR_CODES = [
    "builder_invalid_request", "builder_invalid_files", "builder_invalid_options",
    "builder_no_compiler", "builder_no_sources", "builder_session_not_found",
    "builder_artifact_not_found", "builder_sandbox_confirmation_required",
    "builder_disabled", "builder_toolchain_access",
]

CSP = ("default-src 'self'; frame-ancestors 'none'; "
       "base-uri 'none'; form-action 'none'")


class _ServerHarness:
    def __init__(self, *, host="127.0.0.1", builder=True):
        self.bind_host = host
        self.tmp = tempfile.mkdtemp(prefix="tb-http-")
        self.service = BuilderService(root=self.tmp) if builder else None
        self.registry = build_registry()
        self.server = ToolboxServer(
            self.registry, host=host, port=0, builder=self.service)
        self.thread = threading.Thread(
            target=self.server.serve_forever, args=(0.01,), daemon=True)

    def start(self):
        self.thread.start()
        bound, self.port = self.server.server_address[:2]
        # 0.0.0.0/:: 是监听地址，不能作为客户端目的地址；回环连接本机端口。
        self.host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(bound, bound)
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        if self.service is not None:
            self.service.sandbox.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, method, path, body=None, raw=None, headers=None, timeout=60):
        conn = HTTPConnection(self.host, self.port, timeout=timeout)
        hdrs = dict(headers or {})
        if raw is not None:
            data = raw
            hdrs.setdefault("Content-Type", "application/json")
        elif body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        else:
            data = None
        conn.request(method, path, data, hdrs)
        resp = conn.getresponse()
        payload = resp.read()
        conn.close()
        return resp.status, {k: v for k, v in resp.getheaders()}, payload

    def get_json(self, path, **kw):
        status, headers, payload = self.call("GET", path, **kw)
        return status, headers, json.loads(payload.decode("utf-8"))


class BuilderHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = _ServerHarness().start()

    @classmethod
    def tearDownClass(cls):
        cls.h.stop()

    # ---- 页面 / 静态 / 安全头 -------------------------------------------

    def test_page_and_static_assets(self):
        for path in ("/builder/", "/builder"):
            status, headers, body = self.h.call("GET", path)
            self.assertEqual(status, 200, body[:200])
            self.assertTrue(headers["Content-Type"].startswith("text/html"))
            text = body.decode("utf-8")
            self.assertIn("/static/builder.js", text)
            self.assertIn("/static/builder.css", text)
            self.assertIn('id="bs-editor"', text)
            self.assertEqual(headers["Content-Security-Policy"], CSP)
            self.assertEqual(headers["X-Frame-Options"], "DENY")
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

        status, headers, body = self.h.call("GET", "/builder/?lang=en")
        self.assertEqual(status, 200)
        self.assertIn(b'<html lang="en">', body)

        status, headers, body = self.h.call("GET", "/static/builder.js")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"].split(";")[0], "text/javascript")
        self.assertIn(b"BuilderStudio", body)
        self.assertEqual(headers["Cache-Control"], "no-store")

        status, headers, body = self.h.call("GET", "/static/builder.css")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"].split(";")[0], "text/css")
        self.assertIn(b".bs-", body)

    # ---- 状态 / 文案 / 示例 ---------------------------------------------

    def test_toolchain_status(self):
        status, _, data = self.h.get_json("/api/builder/toolchain")
        self.assertEqual(status, 200)
        result = data["result"]
        self.assertEqual(result["toolchain"]["platform"], sys.platform)
        self.assertIn(result["sandbox"]["kind"],
                      ("appcontainer-job", "job-only", "unshare", "rlimit",
                       "sandbox-exec", "none"))
        self.assertEqual(result["limits"]["max_files"], 200)

    def test_strings_cover_errors_and_match_between_languages(self):
        _, _, zh = self.h.get_json("/api/builder/strings?lang=zh-CN")
        _, _, en = self.h.get_json("/api/builder/strings?lang=en")
        zh_keys, en_keys = set(zh["result"]), set(en["result"])
        self.assertEqual(zh_keys, en_keys)
        for code in BUILDER_ERROR_CODES:
            self.assertIn(f"error.{code}", zh_keys)
            self.assertIn(f"error.{code}", en_keys)
        self.assertTrue(any(k.startswith("builder.") for k in zh_keys))
        # 错误文案非空，且含占位符的键在两种语言里占位符集合一致。
        for key in zh_keys:
            self.assertTrue(zh["result"][key].strip(), key)
        for key in ("error.builder_toolchain_access",):
            self.assertIn("{prefix}", zh["result"][key])
            self.assertIn("{prefix}", en["result"][key])

    def test_sample_endpoint(self):
        _, _, cpp = self.h.get_json("/api/builder/sample?kind=cpp")
        self.assertIn("main.cpp", cpp["result"]["files"])
        _, _, py = self.h.get_json("/api/builder/sample?kind=python")
        self.assertIn("main.py", py["result"]["files"])
        status, _, bad = self.h.get_json("/api/builder/sample?kind=ruby")
        self.assertEqual(status, 400)
        self.assertEqual(bad["error"]["code"], "invalid_request")

    # ---- 请求校验 --------------------------------------------------------

    def test_validation_errors(self):
        cases = [
            ({"kind": "cpp", "files": {}}, "builder_no_sources"),
            ({"kind": "cpp", "files": {"../evil.cpp": "x"}},
             "builder_invalid_files"),
            ({"kind": "rust", "files": {"a.rs": "x"}},
             "builder_invalid_options"),
        ]
        for payload, code in cases:
            with self.subTest(code=code):
                status, headers, body = self.h.call(
                    "POST", "/api/builder/build", body=payload)
                self.assertEqual(status, 400, body[:200])
                data = json.loads(body.decode("utf-8"))
                self.assertEqual(data["error"]["code"], code)
                self.assertEqual(headers["Content-Security-Policy"], CSP)

    def test_malformed_and_wrong_content_type(self):
        status, _, body = self.h.call(
            "POST", "/api/builder/build", raw=b"{not-json",
            headers={"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], "invalid_request")

        status, _, body = self.h.call(
            "POST", "/api/builder/build", raw=b'[1,2,3]',
            headers={"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], "invalid_request")

        status, _, body = self.h.call(
            "POST", "/api/builder/build", raw=b"a=1",
            headers={"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], "invalid_request")

        # 重复 JSON 键在解析阶段即被拒。
        status, _, body = self.h.call(
            "POST", "/api/builder/build",
            raw=b'{"kind":"cpp","files":{},"kind":"python"}',
            headers={"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"]["code"], "invalid_request")

    def test_oversized_body_returns_413(self):
        # 真实 8MiB 上限 +1；服务端有界排空整个 body（排空上限更大），可干净读回。
        big = b" " * (BUILDER_MAX_BODY + 1)
        status, _, body = self.h.call(
            "POST", "/api/builder/build", raw=big,
            headers={"Content-Type": "application/json"}, timeout=60)
        self.assertEqual(status, 413)
        self.assertEqual(json.loads(body)["error"]["code"], "request_too_large")

    # ---- 真实构建/运行/下载 ---------------------------------------------

    @unittest.skipUnless(HAS_CXX, "未检测到 C++ 编译器")
    def test_build_run_download_and_traversal(self):
        status, _, body = self.h.call("POST", "/api/builder/build", body={
            "kind": "cpp", "files": sample_project("cpp"),
            "options": {"target": "app"}, "allow_weak": True,
        })
        self.assertEqual(status, 200, body[:300])
        built = json.loads(body)["result"]
        self.assertTrue(built["ok"], built.get("log"))
        sid = built["sid"]
        # 目标文件名随平台（Windows 为 app.exe，Linux/macOS 为 app），以服务端返回为准。
        target = built["target"]
        self.assertTrue(target)

        status, _, body = self.h.call("POST", "/api/builder/run", body={
            "sid": sid, "stdin": "42 7\n", "timeout": 20, "allow_weak": True})
        self.assertEqual(status, 200, body[:300])
        run = json.loads(body)["result"]
        self.assertTrue(run["ok"], run.get("log"))
        self.assertIn("49", run["log"])

        # 二进制下载：字节与服务端磁盘文件一致，不追加 charset，带下载头。
        status, headers, body = self.h.call(
            "GET", f"/api/builder/artifact/{sid}/{target}")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"].split(";")[0],
                         "application/octet-stream")
        self.assertNotIn("charset", headers["Content-Type"])
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertIn("filename*=UTF-8''", headers["Content-Disposition"])
        disk_path, _, _ = self.h.service.artifact(sid, target)
        self.assertEqual(body, disk_path.read_bytes())
        if sys.platform == "win32":
            self.assertEqual(body[:2], b"MZ")
        elif sys.platform == "darwin":
            self.assertIn(body[:4], (
                b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf",
                b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa\xce"))
        else:
            self.assertEqual(body[:4], b"\x7fELF")

        status, headers, body = self.h.call(
            "GET", f"/api/builder/artifact/{sid}/sources.zip")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"].split(";")[0], "application/zip")
        self.assertGreater(len(body), 0)

        # 目录穿越 / 不存在产物 / 未知会话统一 404。
        for path in (
            f"/api/builder/artifact/{sid}/..%2F..%2Fmeta.json",
            f"/api/builder/artifact/{sid}/missing.bin",
            "/api/builder/artifact/aaaaaaaaaaaaaaaa/missing.bin",
        ):
            with self.subTest(path=path):
                status, _, body = self.h.call("GET", path)
                self.assertEqual(status, 404, body[:200])
                self.assertEqual(
                    json.loads(body)["error"]["code"],
                    "builder_artifact_not_found")

    def test_unknown_api_route_404(self):
        status, _, body = self.h.call("GET", "/api/builder/nope")
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(body)["error"]["code"], "not_found")


class BuilderDisabledTests(unittest.TestCase):
    def test_builder_none_returns_404(self):
        h = _ServerHarness(builder=False).start()
        try:
            status, _, body = h.call("GET", "/builder/")
            self.assertEqual(status, 404)
            self.assertEqual(json.loads(body)["error"]["code"], "not_found")
            status, _, _ = h.call("GET", "/static/builder.js")
            self.assertEqual(status, 404)
            status, _, _ = h.call("GET", "/api/builder/toolchain")
            self.assertEqual(status, 404)
        finally:
            h.stop()

    def test_non_loopback_listener_forbidden(self):
        try:
            h = _ServerHarness(host="0.0.0.0").start()
        except OSError:
            self.skipTest("当前环境不允许绑定 0.0.0.0")
        try:
            # 客户端连回环；守卫依据“监听地址”而非对端地址，故仍应 403。
            status, _, body = h.call("GET", "/builder/")
            self.assertEqual(status, 403, body[:200])
            self.assertEqual(json.loads(body)["error"]["code"],
                             "builder_disabled")
            status, _, _ = h.call("POST", "/api/builder/build", body={})
            self.assertEqual(status, 403)
        finally:
            h.stop()


if __name__ == "__main__":
    unittest.main()
