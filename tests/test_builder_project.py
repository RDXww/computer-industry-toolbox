"""代码工坊项目层纯单测：路径校验、文件校验、Makefile、ZIP、参数分词、会话存储。

不依赖编译器与沙箱，任何平台都应通过。真实编译/运行见
test_builder_integration.py，HTTP 契约见 test_http_builder.py。
"""

import io
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from toolbox.builder.errors import BuilderError
from toolbox.builder.project import (
    MAX_FILES,
    SourceFile,
    build_source_zip,
    generate_makefile,
    normalize_rel_path,
    sample_project,
    sanitize_target,
    split_args,
    split_sources,
    validate_files,
)
from toolbox.builder.store import SessionStore


def expect_code(testcase: unittest.TestCase, code: str, fn, *args, **kwargs):
    with testcase.assertRaises(BuilderError) as ctx:
        fn(*args, **kwargs)
    testcase.assertEqual(ctx.exception.code, code)
    return ctx.exception


class NormalizePathTests(unittest.TestCase):
    def test_accepts_relative_posix_and_backslash(self):
        self.assertEqual(normalize_rel_path("src/a.cpp"), "src/a.cpp")
        self.assertEqual(normalize_rel_path("src\\sub\\b.h"), "src/sub/b.h")
        self.assertEqual(normalize_rel_path("main.py"), "main.py")
        self.assertEqual(normalize_rel_path("  dir/x.cpp  "), "dir/x.cpp")

    def test_rejects_traversal_and_absolute(self):
        for bad in ("../x.cpp", "a/../../b.cpp", "a/./b.cpp", "/etc/passwd",
                    "C:/Windows/x.cpp", "D:\\x.cpp", "//server/share"):
            with self.subTest(bad=bad):
                expect_code(self, "builder_invalid_files", normalize_rel_path, bad)

    def test_rejects_empty_and_illegal(self):
        for bad in ("", "   ", "a//b.cpp", "a\\/b.cpp", "a|b.cpp", "a:b.cpp",
                    'a"b.cpp', "a<b.cpp", "a?b.cpp", "a*b.cpp", "a\x00b.cpp"):
            with self.subTest(bad=bad):
                expect_code(self, "builder_invalid_files", normalize_rel_path, bad)

    def test_rejects_reserved_names(self):
        for bad in ("CON.cpp", "prn", "aux.h", "nul.py", "com1.c", "LPT9.cpp",
                    "src/con.cpp"):
            with self.subTest(bad=bad):
                expect_code(self, "builder_invalid_files", normalize_rel_path, bad)

    def test_rejects_makefile_and_binary_artifacts(self):
        expect_code(self, "builder_invalid_files", normalize_rel_path, "Makefile")
        expect_code(self, "builder_invalid_files", normalize_rel_path, "makefile")
        for bad in ("a.exe", "a.o", "a.obj", "a.dll", "a.so", "a.a", "a.lib",
                    "a.pyc", "a.class", "a.jar", "a.wasm", "x/d.o"):
            with self.subTest(bad=bad):
                expect_code(self, "builder_invalid_files", normalize_rel_path, bad)
        expect_code(self, "builder_invalid_files", normalize_rel_path,
                    "__pycache__/main.cpython-313.pyc")

    def test_name_and_segment_length(self):
        expect_code(self, "builder_invalid_files", normalize_rel_path, "x" * 181)
        long_segment = "d" * 121 + ".cpp"
        expect_code(self, "builder_invalid_files", normalize_rel_path, long_segment)

    def test_subdir_makefile_is_currently_accepted(self):
        # 生成的根 Makefile 不会 include 子目录 Makefile，故子目录同名文件无害；
        # 前端 validateFileName 更严格（任意层级 Makefile 都拦），两层各自锁行为。
        self.assertEqual(normalize_rel_path("src/Makefile"), "src/Makefile")


class ValidateFilesTests(unittest.TestCase):
    def test_accepts_and_sorts(self):
        files = validate_files({"b.cpp": "int b(){}", "a.h": "#pragma once",
                                "a.cpp": '#include "a.h"\n'})
        self.assertEqual([f.name for f in files], ["a.cpp", "a.h", "b.cpp"])
        self.assertTrue(all(isinstance(f, SourceFile) for f in files))

    def test_must_be_object_and_nonempty(self):
        expect_code(self, "builder_invalid_files", validate_files, [("a", "1")])
        expect_code(self, "builder_no_sources", validate_files, {})

    def test_too_many_files(self):
        files = {f"f{i}.cpp": "//x" for i in range(MAX_FILES + 1)}
        expect_code(self, "builder_invalid_files", validate_files, files)

    def test_case_collision_rejected(self):
        # 注：完全相同的 JSON 键在 json.loads 阶段即被 object_pairs_hook 拒绝
        # （见 test_http_builder 的重复键 400）；dict 入参本身无法表达重复键，
        # 因此这里只覆盖“仅大小写不同”的碰撞。
        expect_code(self, "builder_invalid_files", validate_files,
                    {"A.cpp": "1", "a.cpp": "2"})

    def test_content_must_be_text_and_size_limits(self):
        expect_code(self, "builder_invalid_files", validate_files, {"a.cpp": b"x"})
        big = "x" * (256 * 1024 + 1)
        expect_code(self, "builder_invalid_files", validate_files, {"a.cpp": big})
        with patch("toolbox.builder.project.MAX_TOTAL_BYTES", 10):
            expect_code(self, "builder_invalid_files", validate_files,
                        {"a.cpp": "x" * 6, "b.cpp": "y" * 6})

    def test_rejects_bad_name_with_param(self):
        with self.assertRaises(BuilderError) as ctx:
            validate_files({"../x.cpp": "1"})
        self.assertEqual(ctx.exception.params.get("reason"), "parent_traversal")
        self.assertEqual(ctx.exception.params.get("name"), "../x.cpp")


class SplitAndTargetTests(unittest.TestCase):
    def test_split_sources_classification(self):
        files = validate_files({
            "a.cpp": "", "b.cc": "", "c.cxx": "", "d.c++": "",
            "e.c": "", "h.hpp": "", "h.h": "", "m.py": "",
        })
        cpp, c, py = split_sources(files)
        self.assertEqual(sorted(cpp), ["a.cpp", "b.cc", "c.cxx", "d.c++"])
        self.assertEqual(c, ["e.c"])
        self.assertEqual(py, ["m.py"])

    def test_sanitize_target_windows_appends_exe_and_strips_path(self):
        self.assertEqual(sanitize_target("app", True), "app.exe")
        self.assertEqual(sanitize_target("my app", True), "my_app.exe")
        self.assertEqual(sanitize_target("a/b/c.exe", True), "c.exe")
        self.assertEqual(sanitize_target("  ", True), "app.exe")

    def test_sanitize_target_posix_no_exe(self):
        self.assertEqual(sanitize_target("app", False), "app")
        self.assertEqual(sanitize_target("a/b", False), "b")


class MakefileTests(unittest.TestCase):
    def _cpp_files(self):
        return validate_files({"main.cpp": "int main(){}", "util.cpp": "int u(){}",
                               "util.h": "#pragma once"})

    def test_windows_makefile_uses_del_clean(self):
        text = generate_makefile(self._cpp_files(), platform="win32",
                                target="app", static_link=True)
        self.assertIn("TARGET := app.exe", text)
        self.assertIn("CXX_SRCS := main.cpp util.cpp", text)
        # 静态链接参数不写死在 Makefile，而由 runner 以 LDFLAGS=... 命令行注入
        # （make 后端）或直接作为链接参数（direct 后端），Makefile 只保留占位。
        self.assertIn("LDFLAGS ?=", text)
        self.assertIn("$(CXX) $(CXXFLAGS) $(LDFLAGS) -o $@", text)
        self.assertIn("ifeq ($(OS),Windows_NT)", text)
        self.assertIn("del /Q /F", text)
        self.assertIn("rm -f", text)  # else 分支也保留
        # 配方必须 shell 无关：对象与源同目录，不出现 mkdir。
        self.assertNotIn("mkdir", text)
        self.assertIn("%.o: %.cpp", text)

    def test_linux_makefile_uses_rm(self):
        text = generate_makefile(self._cpp_files(), platform="linux",
                                 target="app", static_link=True)
        self.assertIn("TARGET := app", text)
        self.assertIn("rm -f", text)

    def test_link_flags_injected_by_runner(self):
        from toolbox.builder.runner import link_flags
        self.assertEqual(
            link_flags("win32", True),
            ["-static", "-static-libgcc", "-static-libstdc++"])
        self.assertEqual(
            link_flags("linux", True),
            ["-static-libgcc", "-static-libstdc++"])
        self.assertEqual(link_flags("win32", False), [])
        self.assertEqual(link_flags("linux", False), [])
        # macOS（Apple clang/ld64）不支持 GNU 静态运行时标志，按系统惯例动态链接。
        self.assertEqual(link_flags("darwin", True), [])
        self.assertEqual(link_flags("darwin", False), [])

    def test_debug_flag_and_std(self):
        text = generate_makefile(self._cpp_files(), std="c++20", debug=True)
        self.assertIn("-std=c++20", text)
        self.assertIn("-g", text)
        release = generate_makefile(self._cpp_files(), debug=False)
        self.assertNotIn(" -g", release)

    def test_invalid_std_and_no_sources(self):
        with self.assertRaises(BuilderError) as ctx:
            generate_makefile(self._cpp_files(), std="c++99")
        self.assertEqual(ctx.exception.code, "builder_invalid_options")
        with self.assertRaises(BuilderError) as ctx:
            generate_makefile(validate_files({"a.py": "print(1)"}))
        self.assertEqual(ctx.exception.code, "builder_no_sources")

    def test_object_collision_a_cpp_and_a_c(self):
        files = validate_files({"a.cpp": "", "a.c": ""})
        with self.assertRaises(BuilderError) as ctx:
            generate_makefile(files)
        self.assertEqual(ctx.exception.params.get("reason"), "object_collision")


class ZipAndArgsTests(unittest.TestCase):
    def test_source_zip_contains_makefile_and_sources(self):
        files = validate_files({"main.cpp": "int main(){}", "a.h": "#pragma once"})
        data = build_source_zip(files, makefile="TARGET := app")
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
            self.assertEqual(names, {"Makefile", "main.cpp", "a.h"})
            self.assertEqual(zf.read("main.cpp").decode(), "int main(){}")

    def test_source_zip_without_makefile(self):
        data = build_source_zip(validate_files({"m.py": "print(1)"}))
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            self.assertNotIn("Makefile", zf.namelist())

    def test_split_args_quotes_and_backslashes(self):
        self.assertEqual(split_args("a b c"), ["a", "b", "c"])
        self.assertEqual(split_args('"a b" c'), ["a b", "c"])
        self.assertEqual(split_args("'x y' z"), ["x y", "z"])
        self.assertEqual(split_args(r"D:\tools\f.exe --flag=1"),
                         [r"D:\tools\f.exe", "--flag=1"])
        self.assertEqual(split_args("   "), [])
        self.assertEqual(split_args(""), [])


class SampleTests(unittest.TestCase):
    def test_samples_are_valid(self):
        for kind in ("cpp", "python"):
            sample = sample_project(kind)
            self.assertTrue(sample)
            files = validate_files(sample)
            self.assertTrue(files)
        self.assertIn("main.cpp", sample_project("cpp"))
        self.assertIn("main.py", sample_project("python"))


class SessionStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tb-store-")
        self.store = SessionStore(self.tmp, ttl_seconds=3600, max_sessions=24)

    def test_create_get_and_meta(self):
        session = self.store.create_session(kind="cpp", target="app.exe",
                                            files=["main.cpp"])
        fetched = self.store.get_session(session.sid)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.kind, "cpp")
        self.assertEqual(fetched.target, "app.exe")
        self.assertEqual(fetched.files, ["main.cpp"])
        self.assertEqual(self.store.require_session(session.sid).sid, session.sid)

    def test_unknown_and_bad_sid(self):
        self.assertIsNone(self.store.get_session("not-a-valid-sid!!"))
        self.assertIsNone(self.store.get_session("aaaaaaaaaaaaaaaa"))
        with self.assertRaises(BuilderError) as ctx:
            self.store.require_session("aaaaaaaaaaaaaaaa")
        self.assertEqual(ctx.exception.code, "builder_session_not_found")

    def test_write_and_artifact_path_traversal(self):
        session = self.store.create_session()
        self.store.write_source_files(
            session, validate_files({"src/main.cpp": "int main(){}"}))
        self.store.write_bytes(session, "app.exe", b"MZ\x00")
        safe = self.store.artifact_path(session.sid, "app.exe")
        self.assertIsNotNone(safe)
        self.assertEqual(safe.read_bytes(), b"MZ\x00")
        # 穿越/子目录/不存在一律 None。
        for bad in ("../meta.json", "..\\meta.json", "src/main.cpp",
                    "missing.exe", ".", "..", ""):
            self.assertIsNone(self.store.artifact_path(session.sid, bad), bad)

    def test_artifact_path_unknown_session(self):
        self.assertIsNone(self.store.artifact_path("aaaaaaaaaaaaaaaa", "x"))

    def test_ttl_cleanup(self):
        old = self.store.create_session()
        new = self.store.create_session()
        past = time.time() - 99999
        os.utime(old.directory, (past, past))
        removed = self.store.cleanup()
        self.assertGreaterEqual(removed, 1)
        self.assertIsNone(self.store.get_session(old.sid))
        self.assertIsNotNone(self.store.get_session(new.sid))

    def test_max_sessions_evicts_oldest(self):
        store = SessionStore(self.tmp, ttl_seconds=3600, max_sessions=2)
        first = store.create_session()
        time.sleep(0.02)
        second = store.create_session()
        time.sleep(0.02)
        third = store.create_session()  # 创建时触发清理，淘汰最旧
        self.assertIsNone(store.get_session(first.sid))
        self.assertIsNotNone(store.get_session(second.sid))
        self.assertIsNotNone(store.get_session(third.sid))
        self.assertEqual(len([p for p in Path(self.tmp).iterdir() if p.is_dir()]), 2)


if __name__ == "__main__":
    unittest.main()
