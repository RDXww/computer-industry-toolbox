import shutil
import subprocess
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from toolbox.tools import build_registry
from toolbox.web.server import ToolboxServer


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class JsAssetTests(unittest.TestCase):
    def setUp(self):
        self.server = ToolboxServer(build_registry())
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.01,))
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def get(self, path):
        connection = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            connection.request("GET", path)
            response = connection.getresponse()
            body = response.read()
            return response.status, response.headers.get_content_type(), body.decode("utf-8")
        finally:
            connection.close()

    def test_jsonloss_script_served_with_javascript_type(self):
        status, media_type, body = self.get("/static/jsonloss.js")
        self.assertEqual(status, 200)
        self.assertIn("javascript", media_type)
        self.assertIn("parseLossless", body)
        self.assertIn("stringifyLossless", body)

    def test_index_loads_jsonloss_before_app_js(self):
        status, media_type, html = self.get("/")
        self.assertEqual(status, 200)
        self.assertEqual(media_type, "text/html")
        lossless = '<script src="/static/jsonloss.js" defer></script>'
        app = '<script src="/static/app.js" defer></script>'
        self.assertIn(lossless, html)
        self.assertIn(app, html)
        self.assertLess(html.index(lossless), html.index(app))

    def test_download_button_present_in_html(self):
        _, _, html = self.get("/?lang=en")
        self.assertIn('id="download-result"', html)
        self.assertIn("Download result", html)

    def test_node_test_suite_passes(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not installed")
        completed = subprocess.run(
            [node, "--test", "tests/js"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
        self.assertEqual(
            completed.returncode,
            0,
            f"node --test tests/js failed:\nSTDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}",
        )


if __name__ == "__main__":
    unittest.main()
