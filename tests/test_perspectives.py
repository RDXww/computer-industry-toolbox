"""Phase2 事项2：专业视角投影层测试。

覆盖：
- 4 个 JSON profile 的 schema、59 工具恰好一次覆盖、hidden/quick/折叠口径；
- general 由注册表代码生成（零 JSON、零漂移）；
- validate_profile 的 fail-loud 校验与 unlisted_group 未来工具安全网；
- /api/profiles、/api/catalog、/?profile= SSR、非法 profile 400 双语错误页；
- /api/tools 结构不变、/api/run 顶层 profile 忽略而 args.profile 仍拒绝；
- i18n 新键双语齐备、前端源码守卫（无新 innerHTML sink、profile 不进请求体）。

既有 tests/test_web.py 保持零修改，本文件只做增量。
"""

import copy
import json
import re
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from toolbox.core.model import ToolSpec
from toolbox.core.registry import ToolRegistry
from toolbox.i18n import translate
from toolbox.perspectives import (
    FALLBACK_UNLISTED_ID,
    GENERAL_ID,
    ProfileError,
    UnknownProfileError,
    build_catalog,
    general_profile,
    list_profiles,
    load_profiles,
    validate_profile,
)
from toolbox.perspectives.loader import PROFILES_DIR
from toolbox.tools import build_registry
from toolbox.web.server import ToolboxServer

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOCALES = PROJECT_ROOT / "toolbox" / "locales"
STATIC_JS = PROJECT_ROOT / "toolbox" / "web" / "static" / "app.js"
TEMPLATE = PROJECT_ROOT / "toolbox" / "web" / "templates" / "index.html"

PROFILE_IDS = ("student", "frontend", "ops", "security")
# 简报裁定的 12 个全局进阶 ID（三专业视角统一折叠，再剔除各自 hidden）。
GLOBAL_ADVANCED = {
    "encoding.base32", "encoding.morse", "encoding.rot13", "hash.crc32",
    "numeric.ieee754", "format.xml", "time.timezone",
    "interpreter.brainfuck", "interpreter.lisp", "interpreter.stack_vm",
    "misc.endian", "misc.codepage",
}
EXPECTED_HIDDEN = {
    "student": set(),
    "frontend": {
        "encoding.morse", "encoding.rot13",
        "interpreter.brainfuck", "interpreter.lisp", "interpreter.stack_vm",
    },
    "ops": {
        "encoding.morse", "encoding.rot13",
        "interpreter.brainfuck", "interpreter.lisp", "interpreter.stack_vm",
        "misc.color",
    },
    "security": {"misc.color"},
}
EXPECTED_GROUP_COUNTS = {
    "student": 8, "frontend": 9, "ops": 10, "security": 8,
}
EXPECTED_QUICK = {
    "student": 6, "frontend": 6, "ops": 6, "security": 8,
}
# N5：三个折叠进阶组的精确成员集合（硬编码自 docs/PERSPECTIVES.md §3.2–3.4，
# 不得从 JSON 反推；用于锁定 triage「（收）」额外成员，防误增误删）。
EXPECTED_ADVANCED_MEMBERS = {
    "fe-advanced": {
        "encoding.base32", "encoding.charset",
        "hash.sha1", "hash.sha512", "hash.hmac", "hash.crc32", "hash.file", "hash.compare",
        "numeric.base", "numeric.bitwise", "numeric.ieee754",
        "format.xml",
        "time.date_diff", "time.timezone", "time.cron",
        "network.cidr", "network.tcp", "network.dns",
        "interpreter.expression",
        "misc.endian", "misc.codepage",
    },
    "ops-advanced": {
        "encoding.base32", "encoding.html", "encoding.unicode_escape",
        "hash.sha1", "hash.crc32",
        "numeric.ieee754",
        "misc.endian", "misc.codepage",
        "format.xml", "time.timezone", "text.case", "interpreter.expression",
    },
    "sec-advanced": {
        "encoding.base32", "encoding.morse", "encoding.rot13",
        "hash.crc32",
        "numeric.ieee754", "numeric.bytes",
        "misc.endian", "misc.codepage", "misc.naming",
        "format.xml", "format.csv_json",
        "time.timezone", "time.cron",
        "text.stats", "text.case",
        "interpreter.stack_vm", "interpreter.expression",
        "interpreter.brainfuck", "interpreter.lisp",
    },
}
EXPECTED_ADVANCED_GROUP_ID = {
    "frontend": "fe-advanced",
    "ops": "ops-advanced",
    "security": "sec-advanced",
}


def load_raw(profile_id: str) -> dict:
    return json.loads((PROFILES_DIR / f"{profile_id}.json").read_text(encoding="utf-8"))


class ProfileCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()
        cls.all_ids = [tool["id"] for tool in cls.registry.list_tools("zh-CN")]
        assert len(cls.all_ids) == 59
        cls.profiles = load_profiles(cls.registry)
        cls.by_id = {p["id"]: p for p in cls.profiles}

    def test_discovery_order_and_general_generated(self):
        self.assertEqual([p["id"] for p in self.profiles],
                         ["general", "student", "frontend", "ops", "security"])
        self.assertEqual([p["order"] for p in self.profiles], [0, 10, 20, 30, 40])
        general = self.by_id["general"]
        self.assertTrue(general["default"])
        self.assertEqual(general["source"], "<generated:general>")
        # 磁盘上不得存在 general.json（零漂移，代码生成）。
        self.assertFalse((PROFILES_DIR / "general.json").exists())
        # general 10 组与注册表 canonical group 顺序一致，quick 为每组第一个。
        canonical = []
        for tool in self.registry.list_tools("zh-CN"):
            if tool["group"] not in canonical:
                canonical.append(tool["group"])
        self.assertEqual([g["id"] for g in general["groups"]], canonical)
        self.assertEqual(len(general["groups"]), 10)
        # general profile 内 quick 是 ID 字符串列表（loader 结构），catalog 才是工具 dict。
        self.assertEqual(general["quick"], [g["tools"][0] for g in general["groups"]])
        self.assertEqual(len(general["quick"]), 10)
        self.assertEqual(general["hidden"], [])

    def test_each_json_profile_covers_all_tools_exactly_once(self):
        for pid in PROFILE_IDS:
            with self.subTest(profile=pid):
                profile = self.by_id[pid]
                self.assertFalse(profile["default"])
                group_ids = []
                for group in profile["groups"]:
                    self.assertTrue(group["tools"], "组不得为空")
                    group_ids.extend(group["tools"])
                hidden = profile["hidden"]
                # 恰好一次：groups + hidden 多重集 == 59 个注册表 ID。
                combined = group_ids + hidden
                self.assertEqual(sorted(combined), sorted(self.all_ids))
                self.assertEqual(len(combined), 59)
                self.assertEqual(len(set(group_ids)), len(group_ids), "组间/组内不得重复")
                self.assertEqual(len(set(hidden)), len(hidden))
                # hidden 与 group 不相交，且 quick 合法、非 hidden。
                self.assertFalse(set(hidden) & set(group_ids))
                self.assertTrue(set(profile["quick"]) <= set(group_ids))
                self.assertEqual(len(profile["quick"]), len(set(profile["quick"])))
                # 无未知 ID（上面 sorted 相等已覆盖，显式再断言一次便于定位）。
                self.assertFalse(set(combined) - set(self.all_ids))

    def test_hidden_sets_match_adjudication(self):
        for pid, expected in EXPECTED_HIDDEN.items():
            self.assertEqual(set(self.by_id[pid]["hidden"]), expected, pid)

    def test_group_counts_quick_counts_and_collapsed_policy(self):
        for pid in PROFILE_IDS:
            profile = self.by_id[pid]
            with self.subTest(profile=pid):
                self.assertEqual(len(profile["groups"]), EXPECTED_GROUP_COUNTS[pid])
                self.assertEqual(len(profile["quick"]), EXPECTED_QUICK[pid])
                collapsed = [g for g in profile["groups"] if g["collapsed"]]
                if pid == "student":
                    # 红线：student 全显、无 hidden、无折叠组。
                    self.assertEqual(collapsed, [])
                    self.assertEqual(profile["hidden"], [])
                    self.assertTrue(all(not g["collapsed"] for g in profile["groups"]))
                else:
                    # N1：三专业视角恰好一个 collapsed 组，且必须是约定的
                    # *-advanced 组、位于 groups 末位；其余组全部显式展开。
                    expected_id = EXPECTED_ADVANCED_GROUP_ID[pid]
                    self.assertEqual(len(collapsed), 1)
                    self.assertEqual(collapsed[0]["id"], expected_id)
                    self.assertIs(collapsed[0], profile["groups"][-1])
                    self.assertTrue(
                        all(g["collapsed"] is False for g in profile["groups"][:-1]),
                        f"{pid} 除 {expected_id} 外的主组必须全部 collapsed=False",
                    )

    def test_advanced_groups_exact_member_sets(self):
        # N5：三个折叠进阶组的精确成员集合硬编码（权威清单见
        # docs/PERSPECTIVES.md §3.2–3.4），不从 JSON 反推，防误增误删。
        for pid, group_id in EXPECTED_ADVANCED_GROUP_ID.items():
            with self.subTest(profile=pid, group=group_id):
                profile = self.by_id[pid]
                advanced = next(g for g in profile["groups"] if g["id"] == group_id)
                self.assertTrue(advanced["collapsed"])
                expected = EXPECTED_ADVANCED_MEMBERS[group_id]
                self.assertEqual(set(advanced["tools"]), expected)
                self.assertEqual(
                    len(advanced["tools"]), len(expected),
                    "列表存在重复成员（set 相等但长度不符）",
                )

    def test_global_advanced_union_is_in_collapsed_group(self):
        # 简报：12 个全局进阶 ID 取并集，剔除 hidden 后统一进唯一 collapsed 组。
        for pid in ("frontend", "ops", "security"):
            profile = self.by_id[pid]
            collapsed = next(g for g in profile["groups"] if g["collapsed"])
            visible_advanced = GLOBAL_ADVANCED - set(profile["hidden"])
            self.assertTrue(visible_advanced <= set(collapsed["tools"]), pid)
            # hidden 的全局进阶 ID 不得出现在任何组（含折叠组）。
            for hidden_id in profile["hidden"]:
                self.assertNotIn(hidden_id, collapsed["tools"])

    def test_badges_only_on_crypto_intro_groups(self):
        for pid in PROFILE_IDS:
            for group in self.by_id[pid]["groups"]:
                if group.get("badge_zh"):
                    self.assertEqual(group["badge_zh"], "新")
                    self.assertEqual(group["badge_en"], "New")
                    self.assertIn("crypto", group["id"])

    def test_catalog_shape_and_isomorphism_with_api_tools(self):
        tools_zh = self.registry.list_tools("zh-CN")
        for pid in ("general", *PROFILE_IDS):
            for lang in ("zh-CN", "en"):
                with self.subTest(profile=pid, lang=lang):
                    catalog = build_catalog(self.registry, pid, lang, self.profiles)
                    self.assertEqual(
                        set(catalog.keys()),
                        {"profile", "groups", "hidden", "all", "quick"},
                    )
                    self.assertEqual([t["id"] for t in catalog["all"]],
                                     [t["id"] for t in tools_zh])
                    self.assertEqual(len(catalog["all"]), 59)
                    # all 与 /api/tools 同构（同一序列化函数，字段集合一致）。
                    self.assertEqual(set(catalog["all"][0].keys()),
                                     {"id", "group", "group_name", "name", "params",
                                      "name_zh", "name_en"})
                    # hidden 按注册表顺序。
                    hidden_ids = [t["id"] for t in catalog["hidden"]]
                    self.assertEqual(
                        hidden_ids,
                        [tid for tid in self.all_ids if tid in set(self.by_id[pid]["hidden"])],
                    )
                    # quick 工具 dict 与 all 中同 ID 对象一致。
                    by_id = {t["id"]: t for t in catalog["all"]}
                    for tool in catalog["quick"]:
                        self.assertEqual(tool, by_id[tool["id"]])
                    # 每个组的工具都能在 all 中找到且顺序保持 JSON 顺序。
                    for group in catalog["groups"]:
                        self.assertEqual(
                            set(group.keys()),
                            {"id", "name", "collapsed", "badge", "icon", "tools"},
                        )
                        for tool in group["tools"]:
                            self.assertEqual(tool, by_id[tool["id"]])
                        self.assertIn(group["icon"],
                                      {t["group"] for t in tools_zh} | {None})
                    # profile 元数据本地化。
                    meta = catalog["profile"]
                    self.assertEqual(meta["id"], pid)
                    self.assertIn("name", meta)
                    self.assertIn("description", meta)
                    if lang == "en":
                        self.assertTrue(meta["name"].isascii() or pid == "general")


class ValidateProfileTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()
        self.raw = load_raw("student")

    def _validate(self, raw=None, **kwargs):
        kwargs.setdefault("source", "student.json")
        kwargs.setdefault("expected_id", "student")
        kwargs.setdefault("registry", self.registry)
        return validate_profile(
            copy.deepcopy(self.raw if raw is None else raw),
            **kwargs,
        )

    def test_valid_profile_normalized(self):
        profile = self._validate()
        self.assertEqual(profile["id"], "student")
        self.assertFalse(profile["default"])
        self.assertEqual(profile["schema_version"], 1)
        self.assertIsNone(profile["groups"][0]["badge_zh"])

    def test_schema_version_must_be_one(self):
        bad = copy.deepcopy(self.raw)
        bad["schema_version"] = 2
        with self.assertRaises(ProfileError):
            self._validate(bad)

    def test_id_must_match_filename(self):
        bad = copy.deepcopy(self.raw)
        bad["id"] = "other"
        with self.assertRaises(ProfileError):
            self._validate(bad)

    def test_general_not_allowed_in_json(self):
        bad = copy.deepcopy(self.raw)
        bad["id"] = GENERAL_ID
        with self.assertRaises(ProfileError):
            self._validate(bad, expected_id="general.json")

    def test_order_must_be_int_and_unique_checked_at_load(self):
        bad = copy.deepcopy(self.raw)
        bad["order"] = "10"
        with self.assertRaises(ProfileError):
            self._validate(bad)
        bad = copy.deepcopy(self.raw)
        bad["order"] = True
        with self.assertRaises(ProfileError):
            self._validate(bad)

    def test_json_order_zero_and_out_of_range_rejected(self):
        # N2：0 是代码生成 general 的保留 order，JSON 视角不得声明；负数/越界同样拒绝。
        for invalid in (0, -1, 10000):
            bad = copy.deepcopy(self.raw)
            bad["order"] = invalid
            with self.subTest(order=invalid):
                with self.assertRaises(ProfileError) as ctx:
                    self._validate(bad)
                self.assertIn("1–9999", str(ctx.exception))
        # 合法下界 1 可通过 schema 校验（随后可能因覆盖校验失败，故只断言不报 order 错）。
        boundary = copy.deepcopy(self.raw)
        boundary["order"] = 1
        try:
            self._validate(boundary)
        except ProfileError as exc:
            self.assertNotIn("order", str(exc))

    def test_default_true_rejected_for_json(self):
        bad = copy.deepcopy(self.raw)
        bad["default"] = True
        with self.assertRaises(ProfileError):
            self._validate(bad)

    def test_required_bilingual_strings(self):
        for key in ("name_zh", "name_en", "description_zh", "description_en"):
            bad = copy.deepcopy(self.raw)
            bad[key] = "  "
            with self.assertRaises(ProfileError):
                self._validate(bad)

    def test_unknown_tool_id_rejected(self):
        bad = copy.deepcopy(self.raw)
        bad["groups"][0]["tools"].append("nope.tool")
        with self.assertRaises(ProfileError):
            self._validate(bad)

    def test_duplicate_assignment_across_groups_rejected(self):
        bad = copy.deepcopy(self.raw)
        bad["groups"][1]["tools"].append(bad["groups"][0]["tools"][0])
        with self.assertRaises(ProfileError):
            self._validate(bad)

    def test_hidden_overlap_rejected(self):
        bad = copy.deepcopy(self.raw)
        bad["hidden"] = [bad["groups"][0]["tools"][0]]
        with self.assertRaises(ProfileError):
            self._validate(bad)

    def test_quick_hidden_rejected(self):
        bad = copy.deepcopy(self.raw)
        bad["hidden"] = [bad["quick"][0]]
        with self.assertRaises(ProfileError):
            self._validate(bad)

    def test_missing_coverage_rejected(self):
        bad = copy.deepcopy(self.raw)
        removed = bad["groups"][0]["tools"].pop()
        with self.assertRaises(ProfileError) as ctx:
            self._validate(bad)
        self.assertIn(removed, str(ctx.exception))

    def test_badge_must_be_bilingual_pair(self):
        bad = copy.deepcopy(self.raw)
        bad["groups"][0]["badge_zh"] = "新"
        with self.assertRaises(ProfileError):
            self._validate(bad)

    def test_empty_groups_rejected(self):
        bad = copy.deepcopy(self.raw)
        bad["groups"] = []
        with self.assertRaises(ProfileError):
            self._validate(bad)

    def test_unlisted_group_id_collision_rejected(self):
        bad = copy.deepcopy(self.raw)
        bad["unlisted_group"]["id"] = bad["groups"][0]["id"]
        with self.assertRaises(ProfileError):
            self._validate(bad)

    def test_load_profiles_rejects_corrupt_json_with_filename(self):
        with patch("toolbox.perspectives.loader.PROFILES_DIR") as mocked_dir:
            import tempfile
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                (tmp_path / "bad.json").write_text("{not json", encoding="utf-8")
                mocked_dir.__truediv__.side_effect = lambda name: tmp_path / name
                # glob 也需要指向临时目录。
                mocked_dir.glob.side_effect = lambda pattern: list(tmp_path.glob(pattern))
                with self.assertRaises(ProfileError) as ctx:
                    load_profiles(self.registry)
                self.assertIn("bad.json", str(ctx.exception))

    def test_unlisted_group_safety_net_for_future_tool(self):
        # 未来新增工具 test.future 未被任何显式 group/hidden 分配时，
        # catalog 自动收纳进 unlisted_group（JSON 配置 id 或内置 __unlisted__ 兜底）。
        real = build_registry()
        extra = ToolSpec(
            id="test.future", group="misc",
            name_zh="未来工具", name_en="Future Tool",
            params=(), run=lambda args: None,
        )
        fake = ToolRegistry(list(real._specs.values()) + [extra])

        raw = load_raw("student")
        profile = validate_profile(
            raw, source="student.json", expected_id="student",
            registry=fake, require_full_coverage=False,
        )
        catalog = build_catalog(
            fake, "student", "zh-CN", [general_profile(fake), profile]
        )
        last = catalog["groups"][-1]
        self.assertEqual(last["id"], "stu-more")
        self.assertEqual([t["id"] for t in last["tools"]], ["test.future"])
        self.assertTrue(last["collapsed"])

        # 删除 JSON 的 unlisted_group 配置 → 内置兜底 id 与 i18n 名称。
        raw2 = load_raw("student")
        raw2.pop("unlisted_group")
        profile2 = validate_profile(
            raw2, source="student.json", expected_id="student",
            registry=fake, require_full_coverage=False,
        )
        catalog2 = build_catalog(
            fake, "student", "en", [general_profile(fake), profile2]
        )
        last2 = catalog2["groups"][-1]
        self.assertEqual(last2["id"], FALLBACK_UNLISTED_ID)
        self.assertEqual(last2["name"], translate("perspective.unlisted_group_name", "en"))
        self.assertEqual([t["id"] for t in last2["tools"]], ["test.future"])

    def test_shipped_profiles_have_no_unlisted_tools(self):
        # 已交付 profile 不允许依赖安全网兜底：真实注册表下 catalog 组数 == JSON 组数。
        profiles = load_profiles(self.registry)
        for pid in PROFILE_IDS:
            catalog = build_catalog(self.registry, pid, "zh-CN", profiles)
            raw = load_raw(pid)
            self.assertEqual(len(catalog["groups"]), len(raw["groups"]), pid)


class ProfileHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = build_registry()
        cls.server = ToolboxServer(cls.registry)
        cls.thread = threading.Thread(target=cls.server.serve_forever, args=(0.01,))
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def request(self, path, body=None, status=200, media="application/json",
                headers=None, lang=None):
        connection = HTTPConnection(*self.server.server_address, timeout=5)
        method = "GET" if body is None else "POST"
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        hdrs = {"Content-Type": "application/json"} if body is not None else {}
        if headers:
            hdrs.update(headers)
        try:
            connection.request(method, path, body, hdrs)
            response = connection.getresponse()
            data = response.read()
            self.assertEqual(response.status, status, data[:300])
            self.assertEqual(response.headers.get_content_type(), media)
            if lang:
                self.assertEqual(response.headers.get("Content-Language"), lang)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(
                response.headers["Content-Security-Policy"],
                "default-src 'self'; frame-ancestors 'none'; "
                "base-uri 'none'; form-action 'none'",
            )
            parsed = json.loads(data) if media == "application/json" else data.decode("utf-8")
            return response, parsed
        finally:
            connection.close()

    def test_profiles_endpoint_bare_array(self):
        response, data = self.request("/api/profiles")
        self.assertIsInstance(data, list)
        self.assertEqual([p["id"] for p in data],
                         ["general", "student", "frontend", "ops", "security"])
        for profile in data:
            self.assertEqual(
                set(profile.keys()),
                {"id", "name_zh", "name_en", "description_zh", "description_en",
                 "order", "default"},
            )
            self.assertTrue(profile["name_zh"] and profile["name_en"])
            self.assertTrue(profile["description_zh"] and profile["description_en"])
        self.assertTrue(data[0]["default"])
        self.assertTrue(all(not p["default"] for p in data[1:]))

    def test_catalog_endpoint_all_profiles_and_default(self):
        _, default = self.request("/api/catalog")
        self.assertEqual(default["profile"]["id"], GENERAL_ID)
        for pid in ("general", *PROFILE_IDS):
            with self.subTest(pid=pid):
                _, catalog = self.request(f"/api/catalog?profile={pid}")
                self.assertEqual(catalog["profile"]["id"], pid)
                self.assertEqual(len(catalog["all"]), 59)
                self.assertEqual(len(catalog["quick"]), EXPECTED_QUICK.get(pid, 10))

    def test_catalog_tools_match_api_tools_exactly(self):
        # N6：矩阵化到 5 视角 × zh-CN/en（HTTP 层循环请求）：catalog["all"]
        # 必须与 GET /api/tools?lang= 列表（含顺序与每对象键值）逐对象相等；
        # 组内工具同样与 /api/tools 同构。
        for pid in ("general", *PROFILE_IDS):
            for lang in ("zh-CN", "en"):
                with self.subTest(profile=pid, lang=lang):
                    _, tools = self.request(
                        f"/api/tools?lang={lang}",
                        headers={"Accept-Language": lang},
                    )
                    _, catalog = self.request(
                        f"/api/catalog?profile={pid}&lang={lang}",
                        headers={"Accept-Language": lang},
                    )
                    self.assertEqual(catalog["all"], tools)
                    by_id = {tool["id"]: tool for tool in tools}
                    for group in catalog["groups"]:
                        for tool in group["tools"]:
                            self.assertEqual(tool, by_id[tool["id"]])

    def test_catalog_invalid_profile_400_bilingual(self):
        for path in ("/api/catalog?profile=bogus", "/api/catalog?profile=",
                     "/api/catalog?profile=ops&profile=security"):
            with self.subTest(path=path):
                _, data = self.request(path, status=400,
                                       headers={"Accept-Language": "zh-CN"})
                self.assertEqual(data["ok"], False)
                self.assertEqual(data["error"]["code"], "invalid_profile")
                self.assertTrue(data["error"]["message"])
                self.assertNotIn("{", data["error"]["message"])
        _, en = self.request("/api/catalog?profile=bogus", status=400,
                              headers={"Accept-Language": "en"})
        self.assertIn("perspective", en["error"]["message"].lower())

    def test_catalog_bad_lang_falls_back_not_400(self):
        # N4：非法/空/重复 lang 均不 400，且必须真正回退到 Accept-Language
        # 权重解析（不能只断言 200）；断言本地化后的视角名与组名。
        cases = (
            ("lang=fr", "en", "Operations", "Network & Operations"),
            ("lang=", "zh-CN", "运维与 SRE", "网络与运维"),
            ("lang=en&lang=zh-CN", "en", "Operations", "Network & Operations"),
            ("lang=en&lang=zh-CN", "zh-CN", "运维与 SRE", "网络与运维"),
        )
        for query, accept_language, profile_name, group_name in cases:
            with self.subTest(query=query, accept=accept_language):
                _, catalog = self.request(
                    f"/api/catalog?profile=ops&{query}",
                    headers={"Accept-Language": accept_language},
                )
                self.assertEqual(catalog["profile"]["id"], "ops")
                self.assertEqual(catalog["profile"]["name"], profile_name)
                self.assertEqual(catalog["groups"][0]["name"], group_name)

    def test_api_tools_bare_array_unchanged(self):
        response, tools = self.request("/api/tools")
        self.assertIsInstance(tools, list)
        self.assertEqual(len(tools), 59)
        for tool in tools:
            self.assertEqual(
                set(tool.keys()),
                {"id", "group", "group_name", "name", "params", "name_zh", "name_en"},
            )
            self.assertNotIn("profile", tool)

    def test_run_ignores_top_level_profile_but_rejects_args_profile(self):
        baseline_body = {"tool": "encoding.base64", "args": {"text": "中文"}}
        _, baseline = self.request("/api/run", baseline_body)
        self.assertEqual(baseline, {"ok": True, "result": "5Lit5paH"})
        for extra in ("ops", 123, None, {"nested": True}, ["x"], True):
            body = dict(baseline_body, profile=extra)
            _, result = self.request("/api/run", body)
            self.assertEqual(result, baseline, extra)
        # 未知顶层键仍拒绝。
        _, bad = self.request(
            "/api/run",
            {"tool": "encoding.base64", "args": {"text": "a"}, "bogus": 1},
            status=400,
        )
        self.assertEqual(bad["error"]["code"], "invalid_request")
        # profile 不掩盖未知工具。
        _, unknown = self.request(
            "/api/run", {"tool": "nope", "args": {}, "profile": "ops"}, status=404
        )
        self.assertEqual(unknown["error"]["code"], "unknown_tool")
        # args 内 profile 仍走参数绑定拒绝（profile 绝不进 args）。
        _, args_bad = self.request(
            "/api/run",
            {"tool": "encoding.base64", "args": {"text": "a", "profile": "ops"}},
            status=400,
        )
        self.assertEqual(args_bad["error"]["code"], "unknown_parameter")

    def test_ssr_profile_pages(self):
        for pid in ("general", *PROFILE_IDS):
            with self.subTest(pid=pid):
                _, page = self.request(f"/?profile={pid}", media="text/html")
                self.assertIn('id="profile-switch"', page)
                self.assertIn('id="nav-groups"', page)
                self.assertIn('id="hidden-results"', page)
                self.assertIn('id="profile-notice"', page)
                switcher = re.search(
                    r'<select id="profile-switch".*?</select>', page, re.S
                ).group(0)
                self.assertEqual(switcher.count("<option value="), 5)
                self.assertIn(f'<option value="{pid}" selected>', switcher)
                # 全部 59 个 fieldset 仍在（表单不随视角裁剪）。
                self.assertEqual(page.count("<fieldset data-tool="), 59)
                # 组数与 catalog 一致。
                _, catalog = self.request(f"/api/catalog?profile={pid}")
                self.assertEqual(
                    page.count('data-profile-group="'), len(catalog["groups"])
                )
                self.assertEqual(page.count('class="shortcut"'), len(catalog["quick"]))
                # 摘要两段式结构（标题行 + 元数据行）；仅带徽标组加 has-badge。
                self.assertIn('class="summary-title"', page)
                self.assertIn('class="summary-meta"', page)
                if pid in ("security", "student"):
                    self.assertIn('class="group-summary has-badge"', page)
                    self.assertEqual(page.count('class="group-summary has-badge"'), 1)
                else:
                    self.assertNotIn("has-badge", page)

    def test_ssr_hidden_tools_absent_from_nav_but_present_in_form(self):
        _, page = self.request("/?profile=frontend", media="text/html")
        nav_block = page.split('<div id="nav-groups">', 1)[1].split("</div>", 1)[0]
        for hidden_id in EXPECTED_HIDDEN["frontend"]:
            self.assertNotIn(f'href="#{hidden_id}"', nav_block)
            self.assertIn(f'<fieldset data-tool="{hidden_id}"', page)
        # hidden 结果容器服务端为空且隐藏（搜索由前端填充）。
        self.assertIn(
            '<div id="hidden-results" class="hidden-results" hidden', page
        )

    def test_ssr_student_all_groups_expanded_others_advanced_collapsed(self):
        _, student = self.request("/?profile=student", media="text/html")
        nav = student.split('<div id="nav-groups">', 1)[1].split("</div>", 1)[0]
        # student 8 个主组全部默认展开。
        self.assertEqual(nav.count("<details"), 8)
        self.assertEqual(nav.count(" open>"), 8)

        _, ops = self.request("/?profile=ops", media="text/html")
        nav = ops.split('<div id="nav-groups">', 1)[1].split("</div>", 1)[0]
        # 9 个主组展开，唯一 advanced 折叠。
        self.assertEqual(nav.count(" open>"), 9)
        advanced = re.search(
            r'<details[^>]*data-profile-group="ops-advanced"[^>]*>', nav
        ).group(0)
        self.assertNotIn(" open", advanced)

    def test_ssr_unknown_profile_is_400_html_not_json(self):
        for accept, lang_text in (("zh-CN", "未知的专业视角"), ("en", "Unknown perspective")):
            with self.subTest(accept=accept):
                response, page = self.request(
                    "/?profile=bogus", status=400, media="text/html",
                    headers={"Accept-Language": accept},
                )
                self.assertEqual(response.headers.get_content_type(), "text/html")
                self.assertIn(lang_text, page)
                self.assertIn('/?profile=general', page)
                self.assertNotIn('"ok":false', page)
        _, empty = self.request("/?profile=", status=400, media="text/html")
        self.assertIn("专业视角", empty)

    def test_ssr_profile_error_escapes_xss_and_rejects_duplicate(self):
        # m2：未知 profile 原值回显前必须 HTML 转义（escape(quote=True)），
        # 恶意 `<img src=x onerror=...>` 不得作为标签/事件属性进入错误页。
        payload = '<img src=x onerror="window.__xss=1">'
        _, page = self.request(
            "/?profile=" + quote(payload, safe=""),
            status=400, media="text/html",
        )
        self.assertNotIn("<img", page)
        self.assertNotIn('onerror="', page)
        self.assertIn("&lt;img", page)
        self.assertIn("&quot;", page)
        # 重复 profile 参数与空值同属畸形：400 text/html 错误页，不静默取第一个。
        _, duplicate = self.request(
            "/?profile=security&profile=ops", status=400, media="text/html"
        )
        self.assertIn("专业视角", duplicate)
        self.assertIn('class="error-page"', duplicate)
        self.assertNotIn('id="profile-switch"', duplicate)

    def test_ssr_language_href_preserves_profile_except_general(self):
        _, general_en = self.request("/?lang=en", media="text/html")
        self.assertIn('href="/?lang=zh-CN" lang="zh-CN">', general_en)
        _, ops_en = self.request("/?profile=ops&lang=en", media="text/html")
        self.assertIn(
            'href="/?lang=zh-CN&profile=ops" lang="zh-CN">', ops_en
        )
        _, sec_zh = self.request("/?profile=security", media="text/html")
        # 默认中文页的语言切换链接指向英文且保留 profile。
        self.assertIn('href="/?lang=en&profile=security" lang="en">', sec_zh)

    def test_server_fallback_to_general_when_profiles_broken(self):
        with patch("toolbox.web.server.load_profiles",
                   side_effect=RuntimeError("corrupt")):
            server = ToolboxServer(build_registry())
        thread = threading.Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            self.assertEqual([p["id"] for p in server.profiles], [GENERAL_ID])
            connection = HTTPConnection(*server.server_address, timeout=3)
            connection.request("GET", "/api/tools")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            data = json.loads(response.read())
            self.assertEqual(len(data), 59)
            connection.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


class I18nAndFrontendGuardTests(unittest.TestCase):
    def test_new_i18n_keys_parity_and_placeholder_contract(self):
        zh = json.loads((LOCALES / "zh-CN.json").read_text(encoding="utf-8"))
        en = json.loads((LOCALES / "en.json").read_text(encoding="utf-8"))
        keys = [
            "web.profile_label", "web.profile_switch_aria", "web.profile_loading",
            "web.profile_switch_failed", "web.profile_hidden_badge",
            "web.profile_hidden_results_label", "web.profile_hidden_notice",
            "web.profile_view_all", "error.invalid_profile",
            "perspective.general_name", "perspective.general_description",
            "perspective.unlisted_group_name",
        ]
        for key in keys:
            self.assertIn(key, zh)
            self.assertIn(key, en)
            self.assertTrue(zh[key] and en[key])
        # error.invalid_profile 经 _error 渲染时不做 .format，禁止占位符。
        self.assertNotIn("{", zh["error.invalid_profile"])
        self.assertNotIn("{", en["error.invalid_profile"])
        # 带占位符的文案双语占位符集合一致。
        self.assertEqual(
            set(re.findall(r"\{(\w+)\}", zh["web.profile_hidden_notice"])),
            set(re.findall(r"\{(\w+)\}", en["web.profile_hidden_notice"])),
        )
        self.assertEqual(set(zh.keys()), set(en.keys()))

    def test_frontend_contracts_in_source(self):
        js = STATIC_JS.read_text(encoding="utf-8")
        html = TEMPLATE.read_text(encoding="utf-8")
        # 不新增 innerHTML sink（禁止 .innerHTML 属性访问/赋值；注释中的说明文字不算）。
        self.assertNotRegex(js, r"\.innerHTML\b")
        # profile 持久化只走 remember 封装，不直接 setItem；不使用 sessionStorage。
        self.assertIn('remember("toolbox.profile"', js)
        # 注释中提及 sessionStorage 不算使用；与 secret_clear 源码守卫同口径。
        self.assertIsNone(re.search(r"sessionStorage\s*[.\[]", js))
        # 直接 setItem 调用只允许出现在 remember 封装内（node 守卫做计数断言）。
        self.assertEqual(js.count("localStorage.setItem("), 1)
        # /api/run 请求体仍只有 tool/args，profile 不进 args。
        self.assertIn("JSON.stringify({tool: active.dataset.tool, args})", js)
        # 视角切换走 catalog 端点与 AbortController 竞态控制。
        self.assertIn("/api/catalog?profile=", js)
        self.assertIn("AbortController", js)
        # 纯函数挂到 window 供 node vm 测试。
        self.assertIn("window.ToolboxProfiles", js)
        # 模板关键挂载点齐全（switcher 由 views.py 服务端渲染为 $profile_switcher），
        # 且无内联脚本（脚本标签均带 src）。
        for marker in ('id="nav-groups"', 'id="hidden-results"',
                       'id="profile-notice"', 'id="profile-notice-general"',
                       'data-template="$profile_notice_template"',
                       "$profile_switcher"):
            self.assertIn(marker, html)
        views_source = (PROJECT_ROOT / "toolbox" / "web" / "views.py").read_text(
            encoding="utf-8"
        )
        for marker in ('id="profile-switch"', 'id="profile-status"',
                       'data-hidden-badge', 'data-loading', 'data-failed'):
            self.assertIn(marker, views_source)
        for tag in re.findall(r"<script[^>]*>", html):
            self.assertIn("src=", tag)

    def test_no_profile_in_core_layer(self):
        # 依赖方向：core 不得 import web/perspectives（只检查 import 语句，注释允许提及）。
        core_dir = PROJECT_ROOT / "toolbox" / "core"
        forbidden = re.compile(r"^\s*(?:from|import)\s+.*(?:web|perspectives)", re.M)
        for path in core_dir.glob("*.py"):
            source = path.read_text(encoding="utf-8")
            self.assertIsNone(forbidden.search(source), path.name)


if __name__ == "__main__":
    unittest.main()
