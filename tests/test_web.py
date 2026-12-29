import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from html import escape
from http.client import HTTPConnection, RemoteDisconnected
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from toolbox.__main__ import main
from toolbox.i18n import translate
from toolbox.tools import build_registry
from toolbox.web.server import MAX_BODY, ToolboxServer, _Handler


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class WebTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()
        self.server = ToolboxServer(self.registry)
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.01,))
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.assertFalse(self.thread.is_alive())

    def request(self, path, body=None, status=200, media="application/json", lang=None, **headers):
        connection = HTTPConnection(*self.server.server_address, timeout=3)
        method = "GET" if body is None else "POST"
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        if body is not None:
            headers.setdefault("Content-Type", "application/json")
        try:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            data = response.read()
            self.assertEqual(response.status, status, data[:200])
            self.assertEqual(response.headers.get_content_type(), media)
            if lang:
                self.assertEqual(response.headers["Content-Language"], lang)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(int(response.headers["Content-Length"]), len(data))
            return json.loads(data) if media == "application/json" else data.decode("utf-8")
        finally:
            connection.close()

    def test_rendered_catalog_and_controls(self):
        for lang in ("zh-CN", "en"):
            page = self.request("/" if lang == "zh-CN" else "/?lang=en", media="text/html")
            self.assertIn(f'<html lang="{lang}">', page)
            for tool in self.registry.list_tools(lang):
                self.assertIn(f'<h2>{escape(tool["group_name"])}</h2>', page)
                self.assertIn(f'href="#{tool["id"]}">{escape(tool["name"])}<', page)
                self.assertIn(f'<fieldset data-tool="{tool["id"]}"', page)
                self.assertIn(f'<legend>{escape(tool["name"])}</legend>', page)
                for param in tool["params"]:
                    self.assertIn(f'<label>{escape(param["label"])}<', page)
                    for label in param["choice_labels"].values():
                        self.assertIn(f'>{escape(label)}</option>', page)
            self.assertIn('<textarea name="text" required', page)
            self.assertIn('<option value="encode" selected>', page)
            self.assertIn('type="password" name="key"', page)
            self.assertIn('type="checkbox"', page)
            self.assertIn('type="number"', page)
            self.assertIn('type="text"', page)

    def test_secret_controls_render_password_inputs_and_toggle(self):
        # secret 类型：hmac.key、crypto.pbkdf2.password、crypto.password_strength.password、
        # crypto.totp.secret、crypto.totp.code、crypto.jwt.secret、crypto.xor.key，
        # 共 7 个密码框；统一渲染为 password + autocomplete=off + 原生显隐按钮，
        # 不回显 value，按钮 aria 随语言。
        for lang, show_label, hide_label in (
            ("zh-CN", "显示密码", "隐藏密码"),
            ("en", "Show password", "Hide password"),
        ):
            with self.subTest(lang=lang):
                page = self.request(f"/?lang={lang}", media="text/html")
                password_tags = re.findall(r"<input type=\"password\"[^>]*>", page)
                self.assertEqual(len(password_tags), 7)
                self.assertEqual(page.count("data-toggle-secret"), 7)
                self.assertEqual(page.count('data-toggle-secret aria-pressed="false"'), 7)
                # form 与搜索框自身也有 autocomplete=off，这里只约束密码框。
                for tag in password_tags:
                    self.assertIn('autocomplete="off"', tag)
                    self.assertNotIn("value=", tag)
                self.assertIn('name="key"', page)
                self.assertIn('name="password"', page)
                self.assertIn('name="secret"', page)
                # F4：TOTP 验证码 code 也渲染为密码框。
                self.assertIn('type="password" name="code"', page)
                self.assertIn(
                    f'aria-label="{show_label}" data-show-label="{show_label}" '
                    f'data-hide-label="{hide_label}"',
                    page,
                )
                # 旧的按参数名 key 特判已移除：全部密码框都带显隐按钮包裹结构。
                self.assertEqual(page.count('class="secret-field"'), 7)

    def test_browser_language_and_explicit_override(self):
        for header, expected in (
            ("en-US,en;q=0.9,zh-CN;q=0.8", "en"),
            ("zh-Hant-TW,en;q=0.8", "zh-CN"),
            ("fr, zh;q=0.5, EN-GB;q=0.9", "en"),
            ("en;q=0, zh-CN;q=0.7", "zh-CN"),
            ("en;q=bad, fr", "zh-CN"),
        ):
            with self.subTest(header=header):
                headers = {"Accept-Language": header}
                page = self.request("/", media="text/html", lang=expected, **headers)
                self.assertIn(f'<html lang="{expected}">', page)
                other = "zh-CN" if expected == "en" else "en"
                switch = translate("web.language_name", other)
                self.assertIn(f'href="/?lang={other}" lang="{other}">', page)
                self.assertIn(f'</svg>{switch}</a>', page)
                override = self.request(f"/?lang={other}", media="text/html", lang=other, **headers)
                self.assertIn(f'<html lang="{other}">', override)

    def test_browser_and_selected_languages_for_tools_and_errors(self):
        invalid = {"tool": "encoding.base64", "args": {"text": "!", "mode": "decode"}}
        for lang, name_key, title, run, bad_request, bad_base64 in (
            ("zh-CN", "name_zh", "计算机行业工具箱", "运行", "请求格式无效。",
             "Base64 格式无效，请检查字符和末尾的填充。"),
            ("en", "name_en", "IT Toolbox", "Run", "Invalid request format.",
             "Invalid Base64. Check the characters and trailing padding."),
        ):
            with self.subTest(lang=lang):
                headers = {"Accept-Language": lang}
                page = self.request("/", media="text/html", lang=lang, **headers)
                self.assertIn(f"<title>{title}</title>", page)
                self.assertIn(f">{run}</button>", page)
                tools = self.request("/api/tools", lang=lang, **headers)
                for tool in tools:
                    self.assertEqual(tool["name"], tool[name_key])
                error = self.request("/api/run", b"{", 400, lang=lang, **headers)
                self.assertEqual(error["error"], {"code": "invalid_request", "message": bad_request})
                opposite = {"Accept-Language": "zh-CN" if lang == "en" else "en"}
                error = self.request(f"/api/run?lang={lang}", invalid, 400, lang=lang, **opposite)
                self.assertEqual(error["error"], {"code": "invalid_base64", "message": bad_base64})

    def test_invalid_language_uses_browser_language_for_error(self):
        for query in ("lang=", "lang=fr", "lang=en&lang=zh-CN"):
            error = self.request(f"/?{query}", status=400, lang="en", **{"Accept-Language": "en-GB"})
            self.assertEqual(error["error"]["message"], "Invalid request format.")

    def test_grouped_search_index_and_initial_state(self):
        tools = self.registry.list_tools()
        for lang in ("zh-CN", "en"):
            page = self.request(f"/?lang={lang}", media="text/html")
            self.assertEqual(page.count('<details data-group="'), len({tool["group"] for tool in tools}))
            self.assertIn('id="search" type="search"', page)
            self.assertIn('id="no-matches" role="status" hidden', page)
            self.assertIn(f'<p id="guide">{translate("web.guide", lang)}</p>', page)
            self.assertRegex(page, r'<form id="tool-form"[^>]* hidden>')
            self.assertIn('<section id="output" hidden>', page)
            self.assertIn(f'data-label="{translate("web.elapsed", lang)}"', page)
            self.assertIn('id="copy-result" disabled>', page)
            self.assertIn(f'</svg>{translate("web.copy", lang)}</button>', page)
            self.assertIn('id="download-result" disabled>', page)
            self.assertIn(f'</svg>{translate("web.download", lang)}</button>', page)
            self.assertIn('id="copy-status"', page)
            self.assertIn(f'data-downloaded="{translate("web.downloaded", lang)}"', page)
            self.assertIn(f'data-download-failed="{translate("web.download_failed", lang)}"', page)
            for tool in tools:
                english = self.registry.get(tool["id"], "en")["name"]
                keywords = f'{tool["id"]} {tool["name"]} {english}'
                self.assertIn(f'data-search="{escape(keywords)}"', page)
                self.assertIn(f'<fieldset data-tool="{tool["id"]}" hidden disabled>', page)

    def test_home_shortcuts_and_display_controls(self):
        for lang in ("zh-CN", "en"):
            page = self.request(f"/?lang={lang}", media="text/html")
            self.assertIn('aria-controls="drawer" aria-expanded="false"', page)
            self.assertIn(f'<dialog id="drawer" aria-label="{translate("web.menu", lang)}">', page)
            self.assertIn(f'id="theme" aria-pressed="false" aria-label="{translate("web.dark_mode", lang)}"', page)
            self.assertIn(f'data-empty="{translate("web.empty_result", lang)}"', page)
            tools = self.registry.list_tools(lang)
            groups = {}
            for tool in tools:
                groups.setdefault(tool["group"], tool)
            self.assertEqual(page.count('class="shortcut"'), len(groups))
            for group, tool in groups.items():
                self.assertIn(f'id="icon-{group}"', page)
                self.assertIn(f'class="shortcut" href="#{tool["id"]}"', page)
                self.assertIn(f'<strong>{escape(tool["name"])}</strong>', page)

    def test_html_escapes_metadata(self):
        tool = self.registry.get("encoding.base64")
        tool["name"] = '<test & "name">'
        tool["params"][0]["default"] = "</textarea><test>"
        with patch.object(self.registry, "list_tools", return_value=[tool]):
            page = self.request("/", media="text/html")
        self.assertIn(escape(tool["name"]), page)
        self.assertIn("&lt;/textarea&gt;&lt;test&gt;", page)
        self.assertNotIn("<test", page)

    def test_metadata_matches_registry_in_both_languages(self):
        for lang in ("zh-CN", "en"):
            tools = self.request(f"/api/tools?lang={lang}")
            for tool in tools:
                self.assertEqual(tool.pop("name_zh"), self.registry.get(tool["id"])["name"])
                self.assertEqual(tool.pop("name_en"), self.registry.get(tool["id"], "en")["name"])
            self.assertEqual(tools, self.registry.list_tools(lang))

    def test_run_and_localized_errors(self):
        request = {"tool": "encoding.base64", "args": {"text": "中文"}}
        result = self.request("/api/run", request, Origin=self.server.url.rstrip("/"))
        self.assertEqual(result, {"ok": True, "result": "5Lit5paH"})
        for lang in ("en", "zh-CN"):
            for tool, status in (("encoding.base64", 400), ("nonexistent", 404)):
                error = self.request(f"/api/run?lang={lang}", {"tool": tool, "args": {}}, status)
                self.assertEqual(error, self.registry.run(tool, {}, lang))

    def test_bad_payloads_and_size_limit(self):
        for body in (b"{", b"\xff", b"null", b'{"tool":"hash.uuid4","args":[],"args":{}}',
                     b'{"tool":"hash.md5","args":{"text":"a","text":"b"}}',
                     {"tool": []}, {"tool": "hash.uuid4", "args": []}):
            error = self.request("/api/run", body, 400)
            self.assertIs(error["ok"], False)
            self.assertEqual(error["error"]["code"], "invalid_request")
        # R1/N6：旧用例以空 body + 伪造 Content-Length 头探针锁定 413，恰好规避了
        # “整包发送略超 MAX_BODY body 时服务端未读即关连接”的 RST 竞态；这里改为
        # 发送真实的 MAX_BODY+1 字节 body（服务端有界排空后返回结构化 413）。
        oversized = b" " * (MAX_BODY + 1)
        error = self.request("/api/run", oversized, 413)
        self.assertEqual(error["error"]["code"], "request_too_large")

    def test_oversized_body_drained_before_413_under_repeated_load(self):
        # R1/N6 压力回归：整包发送“略超 MAX_BODY”的 body（+4096 与 +1 两个尺寸），
        # 每个尺寸循环 25 次；每次都必须读到完整结构化 413 与安全头，不得出现
        # ConnectionAbortedError(10053)/ConnectionResetError/RemoteDisconnected。
        host, port = self.server.server_address[:2]
        for extra in (4096, 1):
            size = MAX_BODY + extra
            for iteration in range(25):
                with self.subTest(extra=extra, iteration=iteration):
                    connection = HTTPConnection(host, port, timeout=10)
                    try:
                        connection.request(
                            "POST",
                            "/api/run",
                            body=b" " * size,
                            headers={"Content-Type": "application/json"},
                        )
                        response = connection.getresponse()
                        data = response.read()
                        self.assertEqual(response.status, 413, data[:200])
                        self.assertEqual(
                            response.getheader("Content-Type"),
                            "application/json; charset=utf-8",
                        )
                        self.assertEqual(response.getheader("Content-Language"), "zh-CN")
                        self.assertEqual(response.getheader("Server"), "Toolbox")
                        self.assertEqual(response.getheader("Referrer-Policy"), "no-referrer")
                        self.assertEqual(response.getheader("X-Frame-Options"), "DENY")
                        self.assertEqual(
                            response.getheader("Content-Security-Policy"),
                            "default-src 'self'; frame-ancestors 'none'; "
                            "base-uri 'none'; form-action 'none'",
                        )
                        self.assertEqual(
                            int(response.getheader("Content-Length")), len(data)
                        )
                        payload = json.loads(data.decode("utf-8"))
                        self.assertEqual(set(payload), {"ok", "error"})
                        self.assertIs(payload["ok"], False)
                        self.assertEqual(
                            payload["error"]["code"], "request_too_large"
                        )
                        self.assertTrue(payload["error"]["message"])
                    except (
                        ConnectionAbortedError,
                        ConnectionResetError,
                        BrokenPipeError,
                        RemoteDisconnected,
                    ) as exc:
                        self.fail(
                            f"extra={extra} iteration={iteration} 连接被中止：{exc!r}"
                        )
                    finally:
                        connection.close()
        # 压力结束后服务线程仍正常提供服务。
        self.assertEqual(
            self.request("/api/run", {"tool": "hash.uuid4", "args": {}})["ok"],
            True,
        )

    def test_oversized_declared_length_with_stalled_client_does_not_hang(self):
        # R1/N6 边界：①声明 64MiB Content-Length 但只发 16 字节且不关闭写侧（慢客户端）；
        # ②声明 5000 位数字的超长 Content-Length（验证先于 int() 的 413 分支，不得变 500）。
        # 临时把 handler socket 超时缩到 1s：服务端有界等待/超时后仍应尝试返回 413 并
        # 关闭连接，测试自身不得挂死；若协议层 RST 导致响应截断也允许，关键是服务不崩、
        # 端口可用、后续正常请求 200。
        host, port = self.server.server_address[:2]

        def raw_post(content_length: str, body_prefix: bytes) -> bytes:
            head = (
                b"POST /api/run HTTP/1.1\r\n"
                + f"Host: 127.0.0.1:{port}\r\n".encode("ascii")
                + b"Content-Type: application/json\r\n"
                + f"Content-Length: {content_length}\r\n".encode("ascii")
                + b"Connection: close\r\n\r\n"
            )
            sock = socket.create_connection((host, port), timeout=8)
            chunks = []
            try:
                sock.settimeout(8)
                sock.sendall(head + body_prefix)
                while True:
                    try:
                        chunk = sock.recv(65536)
                    except socket.timeout:
                        break
                    if not chunk:
                        break
                    chunks.append(chunk)
            finally:
                sock.close()
            return b"".join(chunks)

        with patch.object(_Handler, "timeout", 1):
            for label, content_length, prefix in (
                ("huge-declared-length", "67108864", b" " * 16),
                ("huge-digit-cl", "9" * 5000, b""),
            ):
                with self.subTest(case=label):
                    raw = raw_post(content_length, prefix)
                    if raw:
                        status_line = raw.split(b"\r\n", 1)[0]
                        self.assertIn(b"413", status_line)
                        if b"request_too_large" in raw:
                            self.assertIn(b'"ok": false', raw)
        # 服务存活并可继续服务。
        self.assertEqual(
            self.request("/api/run", {"tool": "hash.uuid4", "args": {}})["ok"],
            True,
        )

    def test_host_and_origin(self):
        self.request("/", status=403, Host="other.invalid")
        # Origin 校验在读取请求体之前拒绝；m3：发空 body（仍带 Content-Type 与
        # Content-Length: 0、保持 POST），避免 Windows HTTP/1.0 关连接时服务端
        # 未读 body 触发 WinError 10053 RST 竞态（偶发 ConnectionAbortedError）。
        self.request("/api/run", b"", 403, Origin="null")

    def test_static_file_boundaries_and_unknown_routes(self):
        self.assertTrue(self.request("/static/app.css", media="text/css"))
        self.assertTrue(self.request("/static/app.js?v=1", media="text/javascript"))
        self.assertTrue(self.request("/static/jsonloss.js", media="text/javascript"))
        self.assertTrue(self.request("/static/favicon.svg", media="image/svg+xml"))
        for path in ("/missing", "/static/", "/static/.gitkeep", "/static/../server.py",
                     "/static/%2e%2e/templates/index.html", "/static/..%5Cserver.py"):
            self.request(path, status=404)
        # m3：未知路由 404 同样不读 body；空 body 发送以规避未读 body 的 10053 RST 竞态。
        self.request("/missing", b"", 404)

    def test_favicon_link_in_index(self):
        page = self.request("/", media="text/html")
        self.assertIn(
            '<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">',
            page,
        )
        svg = self.request("/static/favicon.svg", media="image/svg+xml")
        self.assertIn("<svg", svg)
        self.assertIn("xmlns=", svg)
        # N7：favicon 经 <link rel=icon> 使用，装饰性 SVG 对辅助技术隐藏，不保留英文 aria-label。
        self.assertIn('aria-hidden="true"', svg)
        self.assertNotIn("aria-label", svg)

    def test_security_headers_and_server_fingerprint(self):
        # X-N1/X-N4：所有响应（含静态资源与 API 错误）都带安全头，Server 不暴露 Python 版本。
        cases = (
            ("GET", "/", None),
            ("GET", "/static/favicon.svg", None),
            ("GET", "/api/tools", None),
            ("POST", "/api/run", {"tool": "hash.uuid4", "args": {}}),
            ("POST", "/api/run", {"tool": "encoding.base64", "args": {"text": "!", "mode": "decode"}}),
        )
        for method, path, payload in cases:
            with self.subTest(method=method, path=path):
                connection = HTTPConnection(*self.server.server_address, timeout=3)
                try:
                    body = json.dumps(payload).encode("utf-8") if payload is not None else None
                    headers = {"Content-Type": "application/json"} if body is not None else {}
                    connection.request(method, path, body, headers)
                    response = connection.getresponse()
                    response.read()
                    self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
                    self.assertEqual(response.headers["X-Frame-Options"], "DENY")
                    self.assertEqual(response.headers["Server"], "Toolbox")
                    self.assertNotIn("Python", response.headers["Server"])
                    # CSP 为 ARCH 契约，逐字保持四条指令，本波不新增 object-src。
                    self.assertEqual(
                        response.headers["Content-Security-Policy"],
                        "default-src 'self'; frame-ancestors 'none'; "
                        "base-uri 'none'; form-action 'none'",
                    )
                finally:
                    connection.close()

    def test_unexpected_error_does_not_stop_service(self):
        body = {"tool": "encoding.base64", "args": {"text": "hello"}}
        with patch.object(self.registry, "run", side_effect=RuntimeError("private detail")):
            error = self.request("/api/run", body, 500)
        self.assertEqual(error["error"]["code"], "internal_error")
        self.assertNotIn("private detail", str(error))
        self.assertEqual(self.request("/api/run", body), {"ok": True, "result": "aGVsbG8="})

    def test_system_exit_is_converged_to_internal_error_over_http(self):
        body = {"tool": "encoding.base64", "args": {"text": "hello"}}
        with patch.object(self.registry, "run", side_effect=SystemExit(7)):
            error = self.request("/api/run", body, 500)
        self.assertEqual(error["error"]["code"], "internal_error")
        # 服务线程仍可继续处理请求。
        self.assertEqual(self.request("/api/run", body), {"ok": True, "result": "aGVsbG8="})


class StartupTests(unittest.TestCase):
    def test_browser_flag_random_port_and_release(self):
        for flags in ([], ["--no-browser"]):
            opened = threading.Event()
            with (patch("sys.argv", ["toolbox", *flags]),
                  patch("sys.stdout", new_callable=StringIO) as output,
                  patch("webbrowser.open", side_effect=lambda url: opened.set()) as browser,
                  patch.object(ToolboxServer, "serve_forever", side_effect=KeyboardInterrupt)):
                main()
                url = output.getvalue().strip()
                if flags:
                    browser.assert_not_called()
                else:
                    self.assertTrue(opened.wait(2))
                    browser.assert_called_once_with(url)
            address = urlsplit(url)
            self.assertEqual(address.hostname, "127.0.0.1")
            self.assertGreater(address.port, 0)
            with ToolboxServer(build_registry(), address.hostname, address.port) as restarted:
                self.assertEqual(restarted.url, url)

    def test_stdout_reconfigured_utf8_under_cp1252_encoding(self):
        # X-N3：PYTHONIOENCODING=cp1252 的非 UTF-8 控制台下，中文 --help 不得崩溃，
        # 且重定向文件必须能按 UTF-8 解码（启动时 reconfigure(errors="replace")）。
        with tempfile.TemporaryDirectory(prefix="toolbox-cp1252-") as tmp:
            output_file = Path(tmp) / "help.txt"
            env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
            with output_file.open("wb") as stream:
                completed = subprocess.run(
                    [sys.executable, "-B", "-m", "toolbox", "--help"],
                    cwd=PROJECT_ROOT,
                    env=env,
                    stdout=stream,
                    stderr=subprocess.STDOUT,
                    timeout=30,
                )
            self.assertEqual(completed.returncode, 0)
            raw = output_file.read_bytes()
            text = raw.decode("utf-8")
            self.assertIn("计算机行业工具箱", text)
