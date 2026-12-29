"""crypto 第一波 Web 端到端：/api/tools 元数据、/api/run 成功/错误双语、
secret 控件 HTML 与密码明文零回显（响应体与 HTML 均不得含密码原文）。"""

import json
import threading
import unittest
from http.client import HTTPConnection

from toolbox.tools import build_registry
from toolbox.web.server import ToolboxServer

SECRET = "Zz-Http-Secret-9f3k!Q"


class CryptoHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()
        cls.server = ToolboxServer(cls.registry)
        cls.thread = threading.Thread(target=cls.server.serve_forever, args=(0.01,), daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def request(self, method, path, payload=None, lang="zh-CN", accept=None):
        connection = HTTPConnection(*self.server.server_address, timeout=8)
        headers = {}
        body = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if accept:
            headers["Accept-Language"] = accept
        try:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            raw = response.read()
            return response.status, dict(response.getheaders()), raw
        finally:
            connection.close()

    def call(self, tool, args, lang="zh-CN"):
        status, headers, raw = self.request(
            "POST", f"/api/run?lang={lang}", {"tool": tool, "args": args}
        )
        return status, headers, raw

    def body(self, raw):
        return json.loads(raw.decode("utf-8"))

    def test_api_tools_lists_crypto_group_and_secret_type(self):
        status, headers, raw = self.request("GET", "/api/tools?lang=en")
        self.assertEqual(status, 200)
        tools = self.body(raw)
        crypto = {t["id"]: t for t in tools if t["group"] == "crypto"}
        self.assertEqual(
            set(crypto),
            {
                "crypto.pbkdf2", "crypto.password_strength", "crypto.token",
                "crypto.totp", "crypto.jwt", "crypto.xor",
            },
        )
        self.assertEqual(crypto["crypto.pbkdf2"]["group_name"], "Cryptography")
        pbkdf2_password = next(
            p for p in crypto["crypto.pbkdf2"]["params"] if p["key"] == "password"
        )
        self.assertEqual(pbkdf2_password["type"], "secret")
        strength_password = crypto["crypto.password_strength"]["params"][0]
        self.assertEqual(strength_password["type"], "secret")
        # 枚举选项双语标签齐全（i18n parity 之外的 HTTP 层抽样）。
        kind = next(p for p in crypto["crypto.token"]["params"] if p["key"] == "kind")
        self.assertEqual(
            set(kind["choice_labels"]),
            {"token_hex", "token_urlsafe", "token_base64", "pin", "api_key"},
        )
        self.assertEqual(kind["choice_labels"]["pin"], "Numeric PIN")
        # hmac key 也已迁移为 secret。
        hmac = next(t for t in tools if t["id"] == "hash.hmac")
        key = next(p for p in hmac["params"] if p["key"] == "key")
        self.assertEqual(key["type"], "secret")

    def test_pbkdf2_hash_verify_and_errors_over_http(self):
        status, headers, raw = self.call(
            "crypto.pbkdf2",
            {"password": SECRET, "iterations": 1000, "salt": "73616c74"},
        )
        self.assertEqual(status, 200, raw[:300])
        self.assertEqual(headers["Content-Language"], "zh-CN")
        payload = self.body(raw)
        self.assertTrue(payload["ok"], payload)
        stored = payload["result"]["stored"]
        self.assertTrue(stored.startswith("pbkdf2_sha256$1000$"))
        self.assertEqual(len(payload["result"]["warnings"]), 1)

        # verify 正确密码：200 + match=true。
        status, _, raw = self.call(
            "crypto.pbkdf2",
            {"mode": "verify", "password": SECRET, "stored": stored},
        )
        self.assertEqual(status, 200, raw[:300])
        self.assertIs(self.body(raw)["result"]["match"], True)

        # verify 错误密码：仍是 200 成功结果 match=false（不是红框错误）。
        status, _, raw = self.call(
            "crypto.pbkdf2",
            {"mode": "verify", "password": "wrong", "stored": stored},
        )
        self.assertEqual(status, 200)
        self.assertIs(self.body(raw)["result"]["match"], False)

        # 非法 salt：400 结构化错误，英文消息随 lang。
        status, headers, raw = self.call(
            "crypto.pbkdf2", {"password": SECRET, "salt": "abc"}, lang="en"
        )
        self.assertEqual(status, 400)
        self.assertEqual(headers["Content-Language"], "en")
        error = self.body(raw)["error"]
        self.assertEqual(error["code"], "invalid_salt")
        self.assertIn("even-length", error["message"])

        # F5：显式空字符串 salt 同样 400（省略 salt 才随机）。
        status, _, raw = self.call(
            "crypto.pbkdf2", {"password": SECRET, "salt": ""}, lang="en"
        )
        self.assertEqual(status, 400)
        self.assertEqual(self.body(raw)["error"]["code"], "invalid_salt")

        # 非法 stored：400。
        status, _, raw = self.call(
            "crypto.pbkdf2",
            {"mode": "verify", "password": SECRET, "stored": "nope"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(self.body(raw)["error"]["code"], "invalid_pbkdf2_format")

    def test_strength_success_and_required_error_bilingual(self):
        status, _, raw = self.call(
            "crypto.password_strength", {"password": "p@ssw0rd"}
        )
        self.assertEqual(status, 200, raw[:300])
        result = self.body(raw)["result"]
        self.assertTrue(result["common"])
        self.assertEqual(result["score"], 0)
        self.assertTrue(result["rules"])
        self.assertTrue(result["suggestions"])
        self.assertIn("fast_offline", result["guess_time"])

        status, headers, raw = self.call("crypto.password_strength", {}, lang="en")
        self.assertEqual(status, 400)
        self.assertEqual(headers["Content-Language"], "en")
        error = self.body(raw)["error"]
        self.assertEqual(error["code"], "required")
        self.assertIn("password", error["message"])

    def test_token_kinds_and_prefix_error(self):
        for kind in ("token_hex", "token_urlsafe", "token_base64", "pin", "api_key"):
            with self.subTest(kind=kind):
                args = {"kind": kind}
                if kind == "pin":
                    args["length"] = 6
                status, _, raw = self.call("crypto.token", args)
                self.assertEqual(status, 200, raw[:300])
                data = self.body(raw)["result"]
                self.assertTrue(data["token"])
                self.assertEqual(data["kind"], kind)
        status, _, raw = self.call("crypto.token", {"prefix": "bad prefix!"})
        self.assertEqual(status, 400)
        self.assertEqual(self.body(raw)["error"]["code"], "invalid_prefix")

    def test_secret_never_echoed_in_any_response(self):
        cases = [
            ("crypto.pbkdf2", {"password": SECRET}),
            ("crypto.pbkdf2", {"password": SECRET, "salt": "abc"}),
            ("crypto.pbkdf2", {"password": SECRET, "iterations": 5}),
            ("crypto.pbkdf2", {"mode": "verify", "password": SECRET, "stored": "x"}),
            ("crypto.password_strength", {"password": SECRET}),
            ("crypto.password_strength", {}),
        ]
        for tool, args in cases:
            with self.subTest(tool=tool, args=list(args)):
                status, _, raw = self.call(tool, args)
                self.assertIn(status, (200, 400))
                self.assertNotIn(SECRET.encode("utf-8"), raw)

    def test_index_html_has_password_controls_without_values(self):
        for lang, show in (("zh-CN", "显示密码"), ("en", "Show password")):
            with self.subTest(lang=lang):
                status, headers, raw = self.request("GET", f"/?lang={lang}")
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"].split(";")[0], "text/html")
                page = raw.decode("utf-8")
                self.assertEqual(page.count('type="password"'), 7)
                self.assertIn("data-toggle-secret", page)
                self.assertIn(f'aria-label="{show}"', page)
                # 密码框不得带 value 回显。
                self.assertNotIn('type="password" name="password" value=', page)
                self.assertNotIn('type="password" name="key" value=', page)
                # 安全头与 CSP 不被新控件破坏。
                self.assertEqual(
                    headers["Content-Security-Policy"],
                    "default-src 'self'; frame-ancestors 'none'; "
                    "base-uri 'none'; form-action 'none'",
                )



SECRET_B32 = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
JWT_SECRET = "Zz-Http-Jwt-Secret-9f3k!Q"
XOR_KEY = "Zz-Http-Xor-Key-9f3k!Q"
PUBLIC_JWT = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ."
    "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
)


class CryptoWave2HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()
        cls.server = ToolboxServer(cls.registry)
        cls.thread = threading.Thread(
            target=cls.server.serve_forever, args=(0.01,), daemon=True
        )
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def request(self, method, path, payload=None, lang="zh-CN"):
        connection = HTTPConnection(*self.server.server_address, timeout=8)
        headers = {}
        body = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        headers["Accept-Language"] = lang
        try:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            raw = response.read()
            return response.status, dict(response.getheaders()), raw
        finally:
            connection.close()

    def call(self, tool, args, lang="zh-CN"):
        return self.request(
            "POST", f"/api/run?lang={lang}",
            {"tool": tool, "args": args}, lang=lang,
        )

    def body(self, raw):
        return json.loads(raw.decode("utf-8"))

    # ---- 元数据 / i18n -------------------------------------------------

    def test_metadata_secret_types_and_choices(self):
        status, _, raw = self.request("GET", "/api/tools?lang=en")
        self.assertEqual(status, 200)
        tools = {t["id"]: t for t in self.body(raw)}

        totp = tools["crypto.totp"]
        params = {p["key"]: p for p in totp["params"]}
        self.assertEqual(params["secret"]["type"], "secret")
        # F4：code 同为 secret（第 7 个密码框）。
        self.assertEqual(params["code"]["type"], "secret")
        self.assertEqual(
            params["mode"]["choice_labels"]["totp_generate"], "Generate TOTP code"
        )
        self.assertEqual(
            params["algorithm"]["choice_labels"]["sha512"],
            "SHA-512",  # 复用既有 choice.sha512 标签
        )
        self.assertEqual(params["digits"]["type"], "int")

        jwt = tools["crypto.jwt"]
        jp = {p["key"]: p for p in jwt["params"]}
        self.assertEqual(jp["secret"]["type"], "secret")
        self.assertEqual(set(jp["algorithm"]["choices"]), {"HS256", "HS384", "HS512"})
        self.assertEqual(jp["algorithm"]["choice_labels"]["HS256"],
                         "HS256 (HMAC-SHA256)")
        self.assertEqual(jp["mode"]["choice_labels"]["sign"], "Sign (sign)")

        xor = tools["crypto.xor"]
        xp = {p["key"]: p for p in xor["params"]}
        self.assertEqual(xp["key"]["type"], "secret")
        self.assertIn("Base64", xp["output"]["choice_labels"]["base64"])

    # ---- TOTP ----------------------------------------------------------

    def test_totp_generate_verify_and_errors_over_http(self):
        status, _, raw = self.call("crypto.totp", {
            "mode": "totp_generate", "secret": SECRET_B32,
            "digits": 8, "timestamp": 59,
        })
        self.assertEqual(status, 200, raw[:300])
        data = self.body(raw)["result"]
        self.assertEqual(data["code"], "94287082")
        self.assertTrue(data["otpauth_uri"].startswith("otpauth://totp/"))
        self.assertIn("replay_protection", data)

        status, _, raw = self.call("crypto.totp", {
            "mode": "totp_verify", "secret": SECRET_B32,
            "code": "94287082", "digits": 8, "timestamp": 59,
        })
        self.assertEqual(status, 200, raw[:300])
        result = self.body(raw)["result"]
        self.assertTrue(result["valid"])
        self.assertEqual(result["matched_step"], 1)
        # verify 响应不得回显 secret。
        self.assertNotIn(SECRET_B32.encode(), raw)

        # 错误验证码：200 + valid=false（不是 400）。
        status, _, raw = self.call("crypto.totp", {
            "mode": "totp_verify", "secret": SECRET_B32,
            "code": "00000000", "digits": 8, "timestamp": 59,
        })
        self.assertEqual(status, 200)
        self.assertFalse(self.body(raw)["result"]["valid"])

        # 非法 base32：400 结构化错误，英文消息。
        status, headers, raw = self.call("crypto.totp", {
            "mode": "totp_verify", "secret": "0INVALID",
            "code": "123456",
        }, lang="en")
        self.assertEqual(status, 400)
        self.assertEqual(headers["Content-Language"], "en")
        error = self.body(raw)["error"]
        self.assertEqual(error["code"], "invalid_base32_secret")
        self.assertIn("Base32", error["message"])
        self.assertNotIn(b"0INVALID", raw)

        # 边界：counter 负数 400 双语。
        status, _, raw = self.call("crypto.totp", {
            "mode": "hotp_generate", "secret": SECRET_B32, "counter": -1,
        })
        self.assertEqual(status, 400)
        self.assertEqual(self.body(raw)["error"]["code"], "invalid_counter")

    # ---- JWT -----------------------------------------------------------

    def test_jwt_sign_verify_alg_none_and_bad_signature_over_http(self):
        status, _, raw = self.call("crypto.jwt", {
            "mode": "sign", "secret": JWT_SECRET,
            "payload": '{"sub":"u1","name":"任"}', "algorithm": "HS384",
        })
        self.assertEqual(status, 200, raw[:300])
        token = self.body(raw)["result"]["token"]
        self.assertNotIn(JWT_SECRET.encode(), raw)

        status, _, raw = self.call("crypto.jwt", {
            "mode": "verify", "token": token, "secret": JWT_SECRET,
        })
        self.assertEqual(status, 200, raw[:300])
        result = self.body(raw)["result"]
        self.assertTrue(result["valid"])
        self.assertEqual(result["algorithm"], "HS384")
        self.assertNotIn(JWT_SECRET.encode(), raw)

        # jwt.io 公开样例。
        status, _, raw = self.call("crypto.jwt", {
            "mode": "verify", "token": PUBLIC_JWT,
            "secret": "your-256-bit-secret", "verify_exp": False,
        })
        self.assertEqual(status, 200)
        self.assertTrue(self.body(raw)["result"]["valid"])

        # alg=none：400 unsupported_algorithm（不是 valid:false）。
        none_token = (
            "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJhIjoxfQ."
        )
        status, headers, raw = self.call("crypto.jwt", {
            "mode": "verify", "token": none_token, "secret": JWT_SECRET,
        }, lang="en")
        self.assertEqual(status, 400)
        self.assertEqual(headers["Content-Language"], "en")
        error = self.body(raw)["error"]
        self.assertEqual(error["code"], "unsupported_algorithm")
        self.assertIn("none", error["message"])

        # 错误密钥：200 + bad_signature。
        status, _, raw = self.call("crypto.jwt", {
            "mode": "verify", "token": token, "secret": "wrong",
        })
        self.assertEqual(status, 200)
        result = self.body(raw)["result"]
        self.assertFalse(result["valid"])
        self.assertEqual(result["reason"], "bad_signature")

        # 非法 payload JSON：400。
        status, _, raw = self.call("crypto.jwt", {
            "mode": "sign", "secret": JWT_SECRET, "payload": "[1,2]",
        })
        self.assertEqual(status, 400)
        self.assertEqual(self.body(raw)["error"]["code"], "invalid_jwt_json")

        # leeway 越界：400。
        status, _, raw = self.call("crypto.jwt", {
            "mode": "verify", "token": token, "secret": JWT_SECRET,
            "leeway": 3601,
        })
        self.assertEqual(status, 400)
        self.assertEqual(self.body(raw)["error"]["code"], "invalid_leeway")

    # ---- XOR -----------------------------------------------------------

    def test_xor_encode_decode_and_errors_over_http(self):
        # 标准向量：key=A, text=B -> 0x03。
        status, _, raw = self.call("crypto.xor", {
            "mode": "encode", "text": "B", "key": "A", "output": "hex",
        })
        self.assertEqual(status, 200, raw[:300])
        self.assertEqual(self.body(raw)["result"]["ciphertext"], "03")

        # 自定义长密钥：成功且响应不回显 key。
        status, _, raw = self.call("crypto.xor", {
            "mode": "encode", "text": "B", "key": XOR_KEY, "output": "hex",
        })
        self.assertEqual(status, 200, raw[:300])
        self.assertNotIn(XOR_KEY.encode(), raw)

        # 用固定密钥的已知密文走 decode。
        status, _, raw = self.call("crypto.xor", {
            "mode": "decode", "text": "202022", "key": "AB", "output": "hex",
        })
        self.assertEqual(status, 200, raw[:300])
        self.assertEqual(self.body(raw)["result"]["text"], "abc")

        status, _, raw = self.call("crypto.xor", {
            "mode": "decode", "text": "zz", "key": "A",
        })
        self.assertEqual(status, 400)
        self.assertEqual(self.body(raw)["error"]["code"], "invalid_hex")

        status, _, raw = self.call("crypto.xor", {
            "mode": "encode", "text": "a", "key": "",
        })
        self.assertEqual(status, 400)
        self.assertEqual(self.body(raw)["error"]["code"], "required")

        # 非法 UTF-8：400 invalid_utf8；安全 M1 后消息/信封不得含候选字节 hex。
        status, _, raw = self.call("crypto.xor", {
            "mode": "decode", "text": "fffe", "key": "A",
        }, lang="en")
        self.assertEqual(status, 400)
        error = self.body(raw)["error"]
        self.assertEqual(error["code"], "invalid_utf8")
        self.assertNotIn("bebf", error["message"].lower())
        self.assertNotIn(b"bebf", raw.lower())
        self.assertIn("2", error["message"])

    def test_xor_invalid_utf8_never_echoes_key_hex_prefix_over_http(self):
        # F1 攻击构造的真实 HTTP 回归：key='K'*300，密文前缀 00 恢复出 key 前缀。
        import re
        key = "K" * 300
        status, _, raw = self.call("crypto.xor", {
            "mode": "decode", "text": "00" * 256 + "ff", "key": key,
        }, lang="en")
        self.assertEqual(status, 400, raw[:300])
        body = self.body(raw)
        self.assertEqual(body["error"]["code"], "invalid_utf8")
        text = raw.decode("utf-8")
        # 原始响应字节中既无字面 key，也无 key 的重复 hex 前缀（大小写均查）。
        self.assertNotIn(key.encode("utf-8"), raw)
        self.assertNotIn(b"4b" * 32, raw.lower())
        self.assertNotIn(b"4B" * 32, raw)
        # 错误消息内所有 hex 串解码后不得包含 key 字节前缀。
        key_prefix = key.encode("utf-8")[:32]
        for token in re.findall(r"[0-9a-fA-F]{2,}", body["error"]["message"]):
            if len(token) % 2:
                continue
            try:
                decoded = bytes.fromhex(token)
            except ValueError:
                continue
            self.assertFalse(
                decoded.startswith(key_prefix) or key_prefix in decoded, token
            )

    # ---- HTML 控件 -----------------------------------------------------

    def test_index_html_renders_new_secret_inputs_without_values(self):
        status, _, raw = self.request("GET", "/?lang=zh-CN")
        self.assertEqual(status, 200)
        page = raw.decode("utf-8")
        self.assertEqual(page.count('type="password"'), 7)
        # 三个新 secret 参数名都存在且密码框无 value 回显。
        for name in ('name="secret"', 'name="key"', 'name="code"'):
            self.assertIn(name, page)
        self.assertNotIn('name="secret" value=', page)
        self.assertNotIn('name="key" value=', page)
        # 新枚举选项渲染为下拉。
        self.assertIn('value="totp_generate"', page)
        self.assertIn('value="HS512"', page)
        self.assertIn('value="base64"', page)


if __name__ == "__main__":
    unittest.main()
