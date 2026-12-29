import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from toolbox.tools import build_registry


class _HeaderHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def do_GET(self):
        self.send_response(204)
        self.send_header("X-Test-Header", "local-only")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format, *args):
        return


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def convert(self, tool, **params):
        result = self.registry.run(f"network.{tool}", params)
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, tool, code, **params):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run(f"network.{tool}", params, lang)
            self.assertIs(result["ok"], False, result)
            self.assertEqual(result["error"]["code"], code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def test_cidr_ipv4_summary(self):
        self.assertEqual(self.convert("cidr", cidr="192.168.1.10/24"), {
            "address": "192.168.1.10",
            "prefix": 24,
            "network": "192.168.1.0",
            "broadcast": "192.168.1.255",
            "netmask": "255.255.255.0",
            "usable_host_count": 254,
            "usable_range": {"first": "192.168.1.1", "last": "192.168.1.254"},
        })

    def test_cidr_boundary_and_invalid_input(self):
        self.assertEqual(self.convert("cidr", cidr="10.0.0.1/31")["usable_host_count"], 0)
        self.assertEqual(self.convert("cidr", cidr="2001:db8::1/126")["broadcast"], None)
        self.assert_error("cidr", "invalid_cidr", cidr="192.168.1.10")

    def test_tcp_probe_uses_loopback_ephemeral_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            port = listener.getsockname()[1]
            data = self.convert("tcp", host="127.0.0.1", port=port, timeout=2)
        self.assertEqual(data["host"], "127.0.0.1")
        self.assertEqual(data["port"], port)
        self.assertTrue(data["open"])
        self.assertEqual(data["status"], "open")

    def test_dns_success_and_structured_not_found(self):
        data = self.convert("dns", hostname="127.0.0.1")
        self.assertIn("127.0.0.1", data["addresses"])
        with patch(
            "toolbox.tools.network.dns.socket.getaddrinfo",
            side_effect=socket.gaierror(socket.EAI_NONAME, "not found"),
        ):
            self.assert_error("dns", "dns_not_found", hostname="name.invalid")

    def test_http_get_reads_only_status_and_headers(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _HeaderHandler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            port = server.server_address[1]
            data = self.convert("http", url=f"http://127.0.0.1:{port}/check")
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
        self.assertEqual(data["status_code"], 204)
        self.assertEqual(data["headers"]["X-Test-Header"], "local-only")
        self.assertNotIn("body", data)

    def test_network_metadata_is_bilingual_and_registered(self):
        tools = [tool for tool in self.registry.list_tools() if tool["group"] == "network"]
        self.assertEqual(
            [tool["id"] for tool in tools],
            ["network.cidr", "network.url", "network.tcp", "network.dns", "network.http"],
        )
        for tool in tools:
            english = self.registry.get(tool["id"], "en")
            self.assertEqual(tool["group_name"], "网络工具")
            self.assertEqual(english["group_name"], "Network tools")
            self.assertNotEqual(tool["name"], english["name"])
            for chinese_param, english_param in zip(tool["params"], english["params"], strict=True):
                self.assertNotEqual(chinese_param["label"], english_param["label"])

    def test_network_input_errors_are_localized(self):
        self.assert_error("tcp", "invalid_port", host="127.0.0.1", port=0)
        self.assert_error("tcp", "invalid_timeout", host="127.0.0.1", port=80, timeout=31)
        self.assert_error("http", "invalid_http_url", url="file:///tmp/no")


if __name__ == "__main__":
    unittest.main()
