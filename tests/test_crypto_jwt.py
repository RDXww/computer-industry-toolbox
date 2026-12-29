"""crypto.jwt 测试：jwt.io 公开 HS256 样例、HS256/384/512 自签自验、
alg=none/RS* 拒绝、错误签名/过期/未生效/非法声明的正常结果语义、
畸形 token 错误码、leeway 边界与 secret 零回显。"""

import base64
import json
import time
import unittest

from toolbox.tools import build_registry

SECRET = "your-256-bit-secret"
SECRET_MARKER = "Zz-Jwt-Secret-9f3k!Q"

# jwt.io 公开样例（HS256，secret=your-256-bit-secret）。
PUBLIC_TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ."
    "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
)


def b64url_raw(obj: dict) -> str:
    raw = json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def make_token(header: dict, payload: dict, signature: str = "sig") -> str:
    return f"{b64url_raw(header)}.{b64url_raw(payload)}.{signature}"


class JwtRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def test_metadata(self):
        meta = self.registry.get("crypto.jwt", "en")
        params = {p["key"]: p for p in meta["params"]}
        self.assertEqual(params["mode"]["choices"], ["decode", "sign", "verify"])
        self.assertEqual(params["secret"]["type"], "secret")
        self.assertEqual(params["algorithm"]["choices"], ["HS256", "HS384", "HS512"])
        self.assertEqual(params["algorithm"]["default"], "HS256")
        self.assertIs(params["verify_exp"]["default"], True)
        self.assertEqual(params["leeway"]["default"], 30)
        self.assertEqual(
            set(params["algorithm"]["choice_labels"]), {"HS256", "HS384", "HS512"}
        )


class JwtPublicKeyAndRoundtripTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def test_jwt_io_public_sample_valid(self):
        result = self.registry.run("crypto.jwt", {
            "mode": "verify", "token": PUBLIC_TOKEN, "secret": SECRET,
            "verify_exp": False,
        })
        self.assertTrue(result["ok"], result)
        data = result["data"]
        self.assertTrue(data["valid"])
        self.assertIsNone(data["reason"])
        self.assertEqual(data["algorithm"], "HS256")
        self.assertEqual(data["payload"]["sub"], "1234567890")
        self.assertEqual(data["claims"]["name"], "John Doe")

    def test_sign_verify_all_hmac_algorithms(self):
        for algorithm in ("HS256", "HS384", "HS512"):
            with self.subTest(algorithm=algorithm):
                signed = self.registry.run("crypto.jwt", {
                    "mode": "sign", "secret": SECRET_MARKER,
                    "payload": '{"sub":"u1","name":"中文","n":42}',
                    "algorithm": algorithm,
                })
                self.assertTrue(signed["ok"], signed)
                token = signed["data"]["token"]
                self.assertEqual(token.count("."), 2)
                header = json.loads(base64.urlsafe_b64decode(
                    token.split(".")[0] + "=="
                ))
                self.assertEqual(header, {"alg": algorithm, "typ": "JWT"})
                # 紧凑序列化：无空格，且保留解析键顺序。
                payload_segment = token.split(".")[1]
                raw = base64.urlsafe_b64decode(payload_segment + "==").decode("utf-8")
                self.assertNotIn(" ", raw)
                self.assertEqual(list(json.loads(raw).keys()), ["sub", "name", "n"])

                verified = self.registry.run("crypto.jwt", {
                    "mode": "verify", "token": token, "secret": SECRET_MARKER,
                })
                self.assertTrue(verified["ok"], verified)
                self.assertTrue(verified["data"]["valid"], verified)
                self.assertEqual(verified["data"]["algorithm"], algorithm)
                self.assertEqual(verified["data"]["payload"]["name"], "中文")

    def test_decode_does_not_verify_and_warns(self):
        result = self.registry.run("crypto.jwt", {
            "mode": "decode", "token": PUBLIC_TOKEN,
        })
        self.assertTrue(result["ok"], result)
        data = result["data"]
        self.assertEqual(data["header"]["alg"], "HS256")
        self.assertEqual(data["payload"]["sub"], "1234567890")
        self.assertEqual(data["signature"], PUBLIC_TOKEN.split(".")[2])
        warning = data["unsigned"]
        self.assertEqual(warning["code"], "unsigned_token")
        self.assertTrue(warning["message_zh"] and warning["message_en"])
        # 伪造签名也能 decode（不验签）。
        forged = PUBLIC_TOKEN.rsplit(".", 1)[0] + ".AAAAAAAA"
        ok = self.registry.run("crypto.jwt", {"mode": "decode", "token": forged})
        self.assertTrue(ok["ok"])


class JwtAlgorithmRejectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def verify(self, token, secret=SECRET):
        return self.registry.run("crypto.jwt", {
            "mode": "verify", "token": token, "secret": secret,
        })

    def test_alg_none_variants_rejected(self):
        for alg in ("none", "None", "NONE", "nOnE"):
            with self.subTest(alg=alg):
                token = make_token({"alg": alg, "typ": "JWT"}, {"a": 1}, signature="")
                result = self.verify(token)
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"]["code"], "unsupported_algorithm")
                # 错误消息携带非秘密的 alg 声明值。
                self.assertIn(alg, result["error"]["message"])

    def test_asymmetric_algorithms_rejected(self):
        for alg in ("RS256", "RS384", "RS512", "ES256", "ES384", "PS256"):
            with self.subTest(alg=alg):
                token = make_token({"alg": alg, "typ": "JWT"}, {"a": 1})
                result = self.verify(token)
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"]["code"], "unsupported_algorithm")
                self.assertIn(alg, result["error"]["message"])

    def test_missing_alg_rejected(self):
        token = make_token({"typ": "JWT"}, {"a": 1})
        result = self.verify(token)
        self.assertEqual(result["error"]["code"], "unsupported_algorithm")

    def test_unsupported_algorithm_bilingual(self):
        token = make_token({"alg": "RS256"}, {})
        zh = self.verify(token)
        en = self.registry.run("crypto.jwt", {
            "mode": "verify", "token": token, "secret": SECRET,
        }, "en")
        self.assertNotEqual(zh["error"]["message"], en["error"]["message"])
        self.assertIn("RS256", en["error"]["message"])


class JwtSignatureAndClaimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def sign(self, payload, secret=SECRET_MARKER, algorithm="HS256"):
        result = self.registry.run("crypto.jwt", {
            "mode": "sign", "secret": secret,
            "payload": json.dumps(payload, ensure_ascii=False),
            "algorithm": algorithm,
        })
        self.assertTrue(result["ok"], result)
        return result["data"]["token"]

    def verify(self, token, secret=SECRET_MARKER, **extra):
        args = {"mode": "verify", "token": token, "secret": secret}
        args.update(extra)
        return self.registry.run("crypto.jwt", args)

    def test_wrong_secret_is_normal_result_bad_signature(self):
        token = self.sign({"sub": "u1"})
        result = self.verify(token, secret="wrong-secret")
        self.assertTrue(result["ok"], result)  # HTTP 200 正常结果
        self.assertFalse(result["data"]["valid"])
        self.assertEqual(result["data"]["reason"], "bad_signature")

    def test_tampered_payload_fails_signature(self):
        token = self.sign({"sub": "u1", "role": "user"})
        header, _payload, sig = token.split(".")
        forged_payload = b64url_raw({"sub": "admin", "role": "admin"})
        result = self.verify(f"{header}.{forged_payload}.{sig}")
        self.assertTrue(result["ok"])
        self.assertFalse(result["data"]["valid"])
        self.assertEqual(result["data"]["reason"], "bad_signature")

    def test_expired_and_leeway(self):
        now = int(time.time())
        expired = self.sign({"exp": now - 100})
        result = self.verify(expired, leeway=30)
        self.assertFalse(result["data"]["valid"])
        self.assertEqual(result["data"]["reason"], "expired")
        # 100 秒偏差在 3600 秒容差内：通过。
        tolerated = self.verify(expired, leeway=3600)
        self.assertTrue(tolerated["data"]["valid"], tolerated)

    def test_verify_exp_false_skips_expiry(self):
        now = int(time.time())
        token = self.sign({"exp": now - 100000})
        result = self.verify(token, verify_exp=False)
        self.assertTrue(result["data"]["valid"], result)

    def test_not_before(self):
        now = int(time.time())
        future = self.sign({"nbf": now + 3600})
        result = self.verify(future, leeway=30)
        self.assertFalse(result["data"]["valid"])
        self.assertEqual(result["data"]["reason"], "not_before")
        tolerated = self.verify(future, leeway=3600)
        self.assertTrue(tolerated["data"]["valid"], tolerated)

    def test_invalid_claim_types_are_normal_results(self):
        for claim in ({"exp": "soon"}, {"nbf": True}, {"iat": "now"}):
            with self.subTest(claim=claim):
                token = self.sign(claim)
                result = self.verify(token)
                self.assertTrue(result["ok"], result)
                self.assertFalse(result["data"]["valid"])
                self.assertEqual(result["data"]["reason"], "invalid_claim")

    def test_time_claims_out_of_reasonable_range_are_invalid_claim(self):
        # F7：10**400 等超大整数不得参与浮点比较/逃逸 OverflowError，
        # 按正常结果 invalid_claim 返回（HTTP 200）。
        for claim in ({"exp": 10**400}, {"nbf": -(10**400)}, {"iat": 10**400}):
            with self.subTest(claim=claim):
                token = self.sign(claim)
                result = self.verify(token)
                self.assertTrue(result["ok"], result)
                self.assertFalse(result["data"]["valid"])
                self.assertEqual(result["data"]["reason"], "invalid_claim")
        # 合理范围内的大整数（约 2033 年）不受范围检查影响。
        token = self.sign({"exp": 2_000_000_000})
        result = self.verify(token)
        self.assertTrue(result["data"]["valid"], result)

    def test_future_iat_beyond_leeway_invalid(self):
        now = int(time.time())
        token = self.sign({"iat": now + 99999})
        result = self.verify(token, leeway=30)
        self.assertEqual(result["data"]["reason"], "invalid_claim")
        # 容差内的轻微未来 iat 不报错。
        near = self.sign({"iat": now + 10})
        self.assertTrue(self.verify(near, leeway=30)["data"]["valid"])

    def test_valid_token_returns_claims(self):
        token = self.sign({"sub": "u1", "exp": int(time.time()) + 3600})
        result = self.verify(token)
        self.assertTrue(result["data"]["valid"])
        self.assertEqual(result["data"]["claims"]["sub"], "u1")
        self.assertEqual(result["data"]["payload"]["sub"], "u1")
        self.assertEqual(result["data"]["leeway"], 30)


class JwtMalformedAndBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def invoke(self, **args):
        return self.registry.run("crypto.jwt", args)

    def assert_error(self, expected_code, **args):
        result = self.invoke(**args)
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"]["code"], expected_code, result)
        return result

    def test_missing_required(self):
        self.assert_error("required", mode="decode")
        self.assert_error("required", mode="sign", payload='{"a":1}')
        self.assert_error("required", mode="sign", secret=SECRET_MARKER)
        self.assert_error("required", mode="verify", token=PUBLIC_TOKEN)
        self.assert_error("required", mode="verify", secret=SECRET_MARKER)

    def test_wrong_segment_count(self):
        for token in ("a.b", "a.b.c.d", "no-dots"):
            with self.subTest(token=token):
                self.assert_error("invalid_jwt", mode="decode", token=token)
                self.assert_error(
                    "invalid_jwt", mode="verify", token=token, secret=SECRET_MARKER
                )

    def test_empty_token_is_required(self):
        self.assert_error("required", mode="decode", token="")
        self.assert_error(
            "required", mode="verify", token="   ", secret=SECRET_MARKER
        )

    def test_token_is_stripped_before_length_and_split(self):
        # F9：首尾空格/制表符/换行在长度上限与分段前剥离，合法公开样例可验证。
        wrapped = f"  \n\t{PUBLIC_TOKEN}\r\n "
        result = self.invoke(
            mode="verify", token=wrapped, secret=SECRET, verify_exp=False
        )
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["data"]["valid"], result)
        # decode 模式同样容忍包裹空白。
        decoded = self.invoke(mode="decode", token=f"\n {PUBLIC_TOKEN} \n")
        self.assertTrue(decoded["ok"], decoded)
        self.assertEqual(decoded["data"]["payload"]["sub"], "1234567890")

    def test_bad_base64url_segment(self):
        token = "!!!.eyJhIjoxfQ.sig"
        self.assert_error("invalid_jwt_segment", mode="decode", token=token)
        self.assert_error(
            "invalid_jwt_segment", mode="verify", token=token, secret=SECRET_MARKER
        )

    def test_header_or_payload_not_json_object(self):
        # header 是 JSON 数组。
        header = b64url_raw([1, 2])
        payload = b64url_raw({"a": 1})
        token = f"{header}.{payload}.sig"
        self.assert_error("invalid_jwt_json", mode="decode", token=token)
        # payload 是 JSON 标量。
        token2 = f"{b64url_raw({'alg': 'HS256'})}.{b64url_raw('scalar')}.sig"
        self.assert_error("invalid_jwt_json", mode="decode", token=token2)

    def test_sign_payload_must_be_object(self):
        for payload in ("[1,2,3]", '"a string"', "123", "null", "{not json"):
            with self.subTest(payload=payload):
                self.assert_error(
                    "invalid_jwt_json", mode="sign",
                    secret=SECRET_MARKER, payload=payload,
                )

    def test_leeway_bounds(self):
        token = self._sign()
        self.assert_error(
            "invalid_leeway", mode="verify", token=token,
            secret=SECRET_MARKER, leeway=-1,
        )
        self.assert_error(
            "invalid_leeway", mode="verify", token=token,
            secret=SECRET_MARKER, leeway=3601,
        )
        # 入口统一校验：decode/sign 模式传入越界 leeway 同样是结构化 400。
        self.assert_error(
            "invalid_leeway", mode="decode", token=token, leeway=-1,
        )
        self.assert_error(
            "invalid_leeway", mode="sign", secret=SECRET_MARKER,
            payload='{"a":1}', leeway=3601,
        )
        self.assertTrue(self.invoke(
            mode="verify", token=token, secret=SECRET_MARKER, leeway=0
        )["ok"])

    def _sign(self):
        result = self.invoke(
            mode="sign", secret=SECRET_MARKER, payload='{"a":1}'
        )
        return result["data"]["token"]

    def test_token_too_large(self):
        token = "a." + "x" * (1_048_577) + ".c"
        self.assert_error("jwt_input_too_large", mode="decode", token=token)

    def test_wrong_types(self):
        self.assert_error("invalid_int", mode="verify", token=PUBLIC_TOKEN,
                          secret=SECRET_MARKER, leeway="abc")
        self.assert_error("invalid_enum", mode="sign", secret=SECRET_MARKER,
                          payload='{}', algorithm="RS256")
        self.assert_error("invalid_bool", mode="verify", token=PUBLIC_TOKEN,
                          secret=SECRET_MARKER, verify_exp="maybe")


class JwtSecretNoEchoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()

    def test_secret_absent_from_all_outputs(self):
        token = self.registry.run("crypto.jwt", {
            "mode": "sign", "secret": SECRET_MARKER, "payload": '{"a":1}',
        })["data"]["token"]
        cases = [
            {"mode": "sign", "secret": SECRET_MARKER, "payload": '{"a":1}'},
            {"mode": "verify", "token": token, "secret": SECRET_MARKER},
            {"mode": "verify", "token": token, "secret": "wrong"},
            {"mode": "verify", "token": make_token({"alg": "RS256"}, {}),
             "secret": SECRET_MARKER},
            {"mode": "verify", "token": "a.b.c", "secret": SECRET_MARKER},
            {"mode": "sign", "secret": SECRET_MARKER, "payload": "[]"},
            {"mode": "decode", "token": token},
        ]
        for args in cases:
            with self.subTest(args=args.get("mode")):
                result = self.registry.run("crypto.jwt", args)
                self.assertNotIn(
                    SECRET_MARKER, json.dumps(result, ensure_ascii=False)
                )


if __name__ == "__main__":
    unittest.main()
