"""前端表单草稿持久化的源码契约测试。

这些测试只做静态契约守门，避免草稿功能回退到 localStorage、把 secret
写入缓存，或在恢复时自动提交。行为级往返与 DOM 恢复由 tests/js/draft_store.test.mjs
覆盖。
"""

import re
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from toolbox.tools import build_registry
from toolbox.web.server import ToolboxServer


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = PROJECT_ROOT / "toolbox" / "web" / "static"
TEMPLATE = PROJECT_ROOT / "toolbox" / "web" / "templates" / "index.html"
SERVER_PY = PROJECT_ROOT / "toolbox" / "web" / "server.py"

APP_JS = STATIC_DIR / "app.js"
DRAFT_JS = STATIC_DIR / "draft-store.js"
APP_CSS = STATIC_DIR / "app.css"


class DraftPersistenceContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = APP_JS.read_text(encoding="utf-8")
        cls.draft = DRAFT_JS.read_text(encoding="utf-8")
        cls.html = TEMPLATE.read_text(encoding="utf-8")
        cls.css = APP_CSS.read_text(encoding="utf-8")

    def test_draft_module_uses_isolated_session_storage_namespace(self):
        self.assertIn("sessionStorage", self.draft)
        self.assertIn("toolbox.drafts.v1", self.draft)
        # 草稿模块自身不得触碰 localStorage；主题/语言/视角仍由 app.js 的旧封装维护。
        self.assertNotIn("localStorage", self.draft)
        self.assertIn("createBrowserStore", self.draft)
        self.assertIn("STORAGE_KEY", self.draft)

    def test_index_loads_draft_module_before_app(self):
        draft_tag = '<script src="/static/draft-store.js" defer></script>'
        app_tag = '<script src="/static/app.js" defer></script>'
        self.assertIn(draft_tag, self.html)
        self.assertIn(app_tag, self.html)
        self.assertLess(self.html.index(draft_tag), self.html.index(app_tag))
        # 仍保持 jsonloss -> draft -> app 的经典脚本顺序。
        lossless_tag = '<script src="/static/jsonloss.js" defer></script>'
        self.assertLess(self.html.index(lossless_tag), self.html.index(draft_tag))

    def test_server_allowlists_draft_asset(self):
        server_source = SERVER_PY.read_text(encoding="utf-8")
        self.assertIn(
            '"/static/draft-store.js": ("draft-store.js", "text/javascript")',
            server_source,
        )

    def test_app_integrates_draft_store_without_direct_session_storage(self):
        self.assertIn("window.ToolboxDrafts", self.app)
        self.assertIn("savePanelDraft", self.app)
        self.assertIn("restorePanelDraft", self.app)
        self.assertIn("flushActiveDraft", self.app)
        self.assertIn('form.addEventListener("input", scheduleDraftSave)', self.app)
        self.assertIn('form.addEventListener("change", scheduleDraftSave)', self.app)
        # 现有前端契约禁止 app.js 直接访问 sessionStorage；所有存储 API 收敛在 draft-store.js。
        self.assertIsNone(re.search(r"sessionStorage\s*[.\[]", self.app))
        self.assertEqual(self.app.count("localStorage.setItem("), 1)

    def test_secret_schema_and_key_name_guards_exist_before_serialization(self):
        # schema 标记分支：type === "secret" / secret === true。
        self.assertIn('field.type === "secret"', self.draft)
        self.assertIn("field.secret === true", self.draft)
        # 键名兜底：密码、令牌、密钥、凭据等大小写不敏感。
        self.assertIn(
            r"password|passwd|secret|token|key|credential",
            self.draft,
        )
        self.assertIn("isSensitiveKey", self.draft)
        self.assertIn("isSecretField", self.draft)

        # 保存路径必须先 sanitize，再序列化写入。
        save_start = self.draft.index("function saveTool(")
        save_end = self.draft.index("function loadTool(", save_start)
        save_region = self.draft[save_start:save_end]
        self.assertLess(
            save_region.index("sanitizeValues(values, schema)"),
            save_region.index("writeRoot(root)"),
        )
        self.assertIn("scrubSensitiveKeys(root)", save_region)

        # 收集 DOM 值时，secret/敏感字段在读取 value 前跳过。
        collect_start = self.draft.index("function collectValues(")
        collect_end = self.draft.index("function applyValues(", collect_start)
        collect_region = self.draft[collect_start:collect_end]
        guard_pos = collect_region.index("if (isSecretField(field)) continue;")
        value_pos = collect_region.index("source.value", guard_pos)
        self.assertLess(guard_pos, value_pos)

        # 恢复后仍调用既有密码框清空逻辑，F5/业务成功清框行为不被草稿覆盖。
        restore_start = self.app.index("function restorePanelDraft(")
        restore_end = self.app.index("function flushActiveDraft(", restore_start)
        restore_region = self.app[restore_start:restore_end]
        self.assertIn("clearSecretInputs(panel)", restore_region)
        self.assertIn("draftStore.applyValues(", restore_region)

    def test_restore_does_not_submit_or_fetch(self):
        restore_start = self.app.index("function restorePanelDraft(")
        restore_end = self.app.index("function flushActiveDraft(", restore_start)
        restore_region = self.app[restore_start:restore_end]
        self.assertNotIn("fetch(", restore_region)
        self.assertNotIn("requestSubmit", restore_region)
        self.assertNotIn("form.submit", restore_region)
        self.assertNotIn('dispatchEvent(new Event("submit"', restore_region)

    def test_tool_switch_flushes_before_reset_and_restores_target(self):
        select_start = self.app.index("function selectTool(")
        select_end = self.app.index('form.addEventListener("submit"', select_start)
        select_region = self.app[select_start:select_end]
        flush_pos = select_region.index("flushActiveDraft();")
        reset_pos = select_region.index("form.reset();")
        restore_pos = select_region.index("restorePanelDraft(active", reset_pos)
        self.assertLess(flush_pos, reset_pos)
        self.assertLess(reset_pos, restore_pos)

    def test_css_hidden_result_wrap_and_badge_rules(self):
        self.assertRegex(
            self.css,
            r"\.hidden-results\s+a\s*\{[^}]*flex-wrap:\s*wrap;[^}]*row-gap:\s*\.3rem;",
            "hidden-results 链接应允许换行并保留行间距",
        )
        self.assertRegex(
            self.css,
            r"\.hidden-tool-name\s*\{[^}]*flex:\s*1 1 auto;[^}]*min-width:\s*0;"
            r"[^}]*overflow-wrap:\s*anywhere;",
        )
        self.assertRegex(
            self.css,
            r"\.hidden-tool-badge\s*\{[^}]*margin-left:\s*auto;",
        )


class DraftAssetHttpTests(unittest.TestCase):
    def setUp(self):
        self.server = ToolboxServer(build_registry())
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.01,))
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_draft_store_is_served_as_javascript(self):
        connection = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            connection.request("GET", "/static/draft-store.js")
            response = connection.getresponse()
            body = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get_content_type(), "text/javascript")
            self.assertIn("toolbox.drafts.v1", body)
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
