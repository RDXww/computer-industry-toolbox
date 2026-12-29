"""代码工坊服务层集成测试：真实工具链编译/运行 + 沙箱门禁与环境净化。

- C++ 用例在检测到 g++/clang++ 时运行（Windows 本机为 MinGW gnu，Linux 为 g++）。
- Python 用例始终运行（解释器即当前 sys.executable）。
- 弱隔离后端（如 Linux 命名空间探测失败后的 rlimit 降级）必须显式 allow_weak=True；
  强隔离后端（Windows AppContainer / 可用 unshare）下该参数无副作用。
"""

import os
import shutil
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from toolbox.builder.compiler import detect_toolchain
from toolbox.builder.errors import BuilderError
from toolbox.builder.project import sample_project
from toolbox.builder.sandbox import (
    RunResult,
    SandboxStatus,
    sanitized_environ,
    toolchain_prefix_for_executable,
)
from toolbox.builder.service import BuilderService
from toolbox.builder.store import SessionStore

TOOLCHAIN = detect_toolchain()
HAS_CXX = TOOLCHAIN.cxx is not None


def _make_service(root: str) -> BuilderService:
    return BuilderService(root=root, toolchain=TOOLCHAIN)


class RealToolchainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="tb-integ-")
        cls.service = _make_service(cls.root)
        # 预热沙箱（Windows 会创建/复用 AppContainer 配置并授权工作区）。
        cls.service.status()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.service.sandbox.close()
        finally:
            shutil.rmtree(cls.root, ignore_errors=True)

    # ---- C++ -------------------------------------------------------------

    @unittest.skipUnless(HAS_CXX, "未检测到 C++ 编译器")
    def test_cpp_multi_file_build_run_and_artifacts(self):
        built = self.service.build({
            "kind": "cpp",
            "files": sample_project("cpp"),
            "options": {"std": "c++17", "debug": True, "static": True,
                        "target": "app"},
            "allow_weak": True,
        })
        self.assertTrue(built["ok"], built.get("log"))
        self.assertEqual(built["exit_code"], 0)
        self.assertIn(built["backend"], ("make", "direct"))
        sid = built["sid"]
        names = {a["name"] for a in built["artifacts"]}
        self.assertIn("sources.zip", names)
        self.assertIn("Makefile", names)
        self.assertIn("app.exe" if sys.platform == "win32" else "app", names)

        run = self.service.run({
            "sid": sid, "stdin": "42 7\n", "timeout": 20, "allow_weak": True,
        })
        self.assertTrue(run["ok"], run.get("log"))
        self.assertIn("49", run["log"])

        # 产物字节与磁盘一致，且为真实 PE/ELF/Mach-O 可执行文件。
        target_name = "app.exe" if sys.platform == "win32" else "app"
        path, ctype, download_name = self.service.artifact(sid, target_name)
        self.assertEqual(download_name, target_name)
        self.assertEqual(ctype, "application/octet-stream")
        data = path.read_bytes()
        if sys.platform == "darwin":
            # macOS 动态链接 libc++ 的 Mach-O 体积较小，下限相应放宽。
            self.assertGreater(len(data), 8_192)
            self.assertIn(data[:4], (
                b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf",
                b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa\xce"))
        else:
            # Windows 全静态 / Linux 静态 libstdc++ 产物通常超过 100KB。
            self.assertGreater(len(data), 100_000)
            if sys.platform == "win32":
                self.assertEqual(data[:2], b"MZ")
            else:
                self.assertEqual(data[:4], b"\x7fELF")

        zip_path, zip_ctype, _ = self.service.artifact(sid, "sources.zip")
        self.assertEqual(zip_ctype, "application/zip")
        import zipfile
        with zipfile.ZipFile(zip_path) as zf:
            self.assertIn("main.cpp", zf.namelist())
            self.assertIn("add.cpp", zf.namelist())

    @unittest.skipUnless(HAS_CXX, "未检测到 C++ 编译器")
    def test_cpp_empty_stdin_falls_back_to_defaults(self):
        built = self.service.build({
            "kind": "cpp", "files": sample_project("cpp"),
            "options": {"target": "app"}, "allow_weak": True,
        })
        self.assertTrue(built["ok"], built.get("log"))
        run = self.service.run({
            "sid": built["sid"], "stdin": "", "timeout": 20, "allow_weak": True,
        })
        self.assertTrue(run["ok"], run.get("log"))
        self.assertIn("sum = 5", run["log"])

    @unittest.skipUnless(HAS_CXX, "未检测到 C++ 编译器")
    def test_cpp_compile_error_returns_failure_with_log(self):
        built = self.service.build({
            "kind": "cpp",
            "files": {"main.cpp": "int main( {{{\n"},
            "options": {"target": "broken"},
            "allow_weak": True,
        })
        self.assertFalse(built["ok"])
        self.assertIsNotNone(built["exit_code"])
        self.assertNotEqual(built["exit_code"], 0)
        self.assertTrue(built["log"].strip())
        self.assertIn("error", built["log"].lower())

    @unittest.skipUnless(HAS_CXX, "未检测到 C++ 编译器")
    def test_cpp_direct_backend_shell_free(self):
        built = self.service.build({
            "kind": "cpp", "files": sample_project("cpp"),
            "options": {"backend": "direct", "target": "direct-app"},
            "allow_weak": True,
        })
        self.assertTrue(built["ok"], built.get("log"))
        self.assertEqual(built["backend"], "direct")
        run = self.service.run({
            "sid": built["sid"], "stdin": "1 2\n", "timeout": 20,
            "allow_weak": True,
        })
        self.assertTrue(run["ok"], run.get("log"))
        self.assertIn("3", run["log"])

    # ---- Python ----------------------------------------------------------

    def test_python_build_and_run_with_stdin(self):
        built = self.service.build({
            "kind": "python", "files": sample_project("python"),
            "options": {"entry": "main.py"}, "allow_weak": True,
        })
        self.assertTrue(built["ok"], built.get("log"))
        self.assertEqual(built["stage"], "check")
        self.assertEqual(built["backend"], "python")
        run = self.service.run({
            "sid": built["sid"], "entry": "main.py",
            "stdin": "World\n", "timeout": 20, "allow_weak": True,
        })
        self.assertTrue(run["ok"], run.get("log"))
        self.assertIn("Hello, World!", run["log"])

    def test_python_build_checks_every_submitted_file(self):
        # 入口合法但辅助模块有语法错误：构建（语法检查）必须失败并点名该文件，
        # 而不是等到运行 import 时才暴露。
        broken = self.service.build({
            "kind": "python",
            "files": {
                "main.py": "import badmod\n",
                "badmod.py": "def broken(:\n",
            },
            "options": {"entry": "main.py"}, "allow_weak": True,
        })
        self.assertFalse(broken["ok"], broken.get("log"))
        self.assertNotEqual(broken["exit_code"], 0)
        self.assertIn("badmod.py", broken["log"])
        low = broken["log"].lower()
        self.assertTrue(
            "syntaxerror" in low or "invalid syntax" in low,
            broken["log"])

        # 合法多文件工程：一次编译全部 .py，回显命令包含每个文件。
        ok = self.service.build({
            "kind": "python", "files": sample_project("python"),
            "options": {"entry": "main.py"}, "allow_weak": True,
        })
        self.assertTrue(ok["ok"], ok.get("log"))
        self.assertIn("greet.py", ok["log"])
        self.assertIn("main.py", ok["log"])

    def test_python_timeout_kills_process(self):
        built = self.service.build({
            "kind": "python",
            "files": {"sleep.py": "import time\ntime.sleep(30)\n"},
            "options": {"entry": "sleep.py"}, "allow_weak": True,
        })
        self.assertTrue(built["ok"], built.get("log"))
        run = self.service.run({
            "sid": built["sid"], "entry": "sleep.py",
            "timeout": 2, "allow_weak": True,
        })
        self.assertTrue(run["timed_out"])
        self.assertFalse(run["ok"])

    # ---- 选项/请求校验（沙箱准备前后都应被拦截） -------------------------

    def test_invalid_kind_and_non_dict(self):
        with self.assertRaises(BuilderError) as ctx:
            self.service.build({"kind": "rust", "files": {}})
        self.assertEqual(ctx.exception.code, "builder_invalid_options")
        with self.assertRaises(BuilderError) as ctx:
            self.service.build(["not", "a", "dict"])
        self.assertEqual(ctx.exception.code, "builder_invalid_request")

    def test_run_unknown_session(self):
        with self.assertRaises(BuilderError) as ctx:
            self.service.run({"sid": "aaaaaaaaaaaaaaaa", "allow_weak": True})
        self.assertEqual(ctx.exception.code, "builder_session_not_found")


class WeakSandboxGateTests(unittest.TestCase):
    """弱隔离后端必须显式确认；用桩沙箱避免依赖真实降级路径。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tb-weak-")
        self.store = SessionStore(self.tmp)

        class _StubStatus:
            kind = "rlimit"
            enforced = False
            network_blocked = False
            filesystem_isolated = False
            detail = "stub-weak"
            prefixes_granted: list[str] = []

            @staticmethod
            def as_dict():
                return {
                    "kind": "rlimit", "enforced": False,
                    "network_blocked": False, "filesystem_isolated": False,
                    "platform": sys.platform, "detail": "stub-weak",
                    "prefixes_granted": [],
                }

        class _StubSandbox:
            def __init__(self):
                self.status = _StubStatus()
                self.run_calls = 0

            def prepare(self):
                return self.status

            def ensure_prefix(self, prefix, probe_argv=None):
                return True

            def run(self, argv, **kwargs):
                self.run_calls += 1
                return RunResult(returncode=0, stdout="", stderr="")

            def close(self):
                pass

        self.sandbox = _StubSandbox()
        # 强制 direct，避免桩工具链 make 行为影响断言；工具链用真实探测结果。
        self.toolchain = replace(TOOLCHAIN, make=None, make_gnu=False)
        self.service = BuilderService(
            store=self.store, sandbox=self.sandbox, toolchain=self.toolchain)
        self.service._prepared = True

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_build_requires_confirmation_without_flag(self):
        with self.assertRaises(BuilderError) as ctx:
            self.service.build({"kind": "cpp", "files": sample_project("cpp")})
        self.assertEqual(ctx.exception.code,
                         "builder_sandbox_confirmation_required")
        self.assertEqual(ctx.exception.status, 403)
        self.assertEqual(self.sandbox.run_calls, 0)

    def test_build_proceeds_with_confirmation(self):
        result = self.service.build({
            "kind": "cpp", "files": sample_project("cpp"),
            "options": {"backend": "direct"}, "allow_weak": True,
        })
        # 桩沙箱不产出真实二进制，因此 ok=False，但门禁已放行且确实尝试执行。
        self.assertFalse(result["ok"])
        self.assertEqual(result["backend"], "direct")
        self.assertFalse(result["sandbox"]["enforced"])
        self.assertGreater(self.sandbox.run_calls, 0)

    def test_run_also_requires_confirmation(self):
        session = self.store.create_session(kind="python", entry="main.py")
        with self.assertRaises(BuilderError) as ctx:
            self.service.run({"sid": session.sid, "entry": "main.py"})
        self.assertEqual(ctx.exception.code,
                         "builder_sandbox_confirmation_required")


class EnvironmentAndPrefixTests(unittest.TestCase):
    def test_sanitized_environ_allowlist_strips_secrets(self):
        with patch.dict(os.environ, {
            "DOUBAO_OFFICE_CLI_TOKEN": "secret-token",
            "DOUBAO_OFFICE_USER_ACCESS_TOKEN": "secret-user-token",
            "PYTHONPYCACHEPREFIX": r"C:\outside\pyc",
            "PYTHONPATH": r"D:\outside\site-packages",
            "PIP_INDEX_URL": "https://example.invalid/simple",
            "HTTP_PROXY": "http://proxy.invalid:8080",
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
        }, clear=False):
            env = sanitized_environ()
        for banned in ("DOUBAO_OFFICE_CLI_TOKEN",
                       "DOUBAO_OFFICE_USER_ACCESS_TOKEN",
                       "PYTHONPYCACHEPREFIX", "PYTHONPATH",
                       "PIP_INDEX_URL", "HTTP_PROXY"):
            self.assertNotIn(banned, env, banned)
        self.assertIn("PATH", env)
        self.assertIn("SYSTEMROOT", env)

    def test_prefix_inference(self):
        if sys.platform == "win32":
            self.assertEqual(
                toolchain_prefix_for_executable(r"D:\mingw64\bin\g++.exe"),
                Path(r"D:\mingw64"))
            self.assertEqual(
                toolchain_prefix_for_executable(r"C:\Python313\python.exe"),
                Path(r"C:\Python313"))
        else:
            self.assertEqual(
                toolchain_prefix_for_executable("/usr/bin/g++"), Path("/usr"))
            self.assertEqual(
                toolchain_prefix_for_executable("/opt/py/bin/python3"),
                Path("/opt/py"))


if __name__ == "__main__":
    unittest.main()
