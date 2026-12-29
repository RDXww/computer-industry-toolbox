"""构建/运行的具体执行逻辑：Makefile 后端与 shell-free 直调后端。

所有子进程都通过 :class:`~toolbox.builder.sandbox.Sandbox` 启动，因此在
Windows 上会进入 AppContainer + Job Object，在 Linux 上进入命名空间/资源
限制。本模块不接触 HTTP，也不直接管理会话目录（由 service/store 负责）。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .compiler import Toolchain
from .errors import BuilderError
from .project import (
    SourceFile,
    _object_path,
    split_sources,
    split_args,
)
from .sandbox import Sandbox, toolchain_prefix_for_executable

BUILD_TIMEOUT = 180
RUN_TIMEOUT_DEFAULT = 10
RUN_TIMEOUT_MIN = 1
RUN_TIMEOUT_MAX = 30


def cxx_flags(std: str, debug: bool) -> list[str]:
    flags = [f"-std={std}", "-Wall", "-Wextra", "-O2"]
    if debug:
        flags.append("-g")
    return flags


def c_flags(debug: bool) -> list[str]:
    flags = ["-std=c11", "-Wall", "-Wextra", "-O2"]
    if debug:
        flags.append("-g")
    return flags


def link_flags(platform: str, static_link: bool) -> list[str]:
    if not static_link:
        return []
    if platform == "win32":
        return ["-static", "-static-libgcc", "-static-libstdc++"]
    if platform == "darwin":
        # Apple clang/ld64 使用 libc++，不支持 GNU 的 -static-libgcc/-static-libstdc++，
        # 主可执行文件也不支持 -static；macOS 按系统惯例动态链接 libSystem，故为空。
        return []
    return ["-static-libgcc", "-static-libstdc++"]


def _display(argv: list[str]) -> str:
    return "$ " + subprocess.list2cmdline([str(a) for a in argv])


def _ensure_toolchain_access(sandbox: Sandbox, toolchain: Toolchain) -> None:
    for executable in (toolchain.cxx, toolchain.cc):
        if not executable:
            continue
        prefix = toolchain_prefix_for_executable(executable)
        if prefix is None:
            continue
        if not sandbox.ensure_prefix(prefix, [executable, "--version"]):
            raise BuilderError(
                "builder_toolchain_access", 503, prefix=str(prefix))


def build_cpp(session_dir: Path, files: list[SourceFile], toolchain: Toolchain,
              sandbox: Sandbox, *, std: str = "c++17", debug: bool = True,
              static_link: bool = True, target: str = "app",
              backend: str = "auto") -> dict:
    """构建 C/C++ 项目。返回不含 artifacts 列表的执行结果。"""
    if not toolchain.cxx:
        raise BuilderError("builder_no_compiler", 503, platform=toolchain.platform)
    _ensure_toolchain_access(sandbox, toolchain)

    cpp_srcs, c_srcs, _ = split_sources(files)
    if not cpp_srcs and not c_srcs:
        raise BuilderError("builder_no_sources", 400, kind="cpp")

    is_win = toolchain.platform == "win32"
    target_name = target
    if is_win and not target_name.lower().endswith(".exe"):
        target_name += ".exe"

    cxx = toolchain.cxx
    cc = toolchain.cc or cxx
    cxxf = cxx.replace("\\", "/")
    ccf = cc.replace("\\", "/")
    cxxflags = cxx_flags(std, debug)
    cflags = c_flags(debug)
    ldflags = link_flags(toolchain.platform, static_link)

    logs: list[str] = []
    used_backend = "direct"
    exit_code: int | None = None
    timed_out = False

    use_make = backend in ("auto", "make") and toolchain.make and toolchain.make_gnu
    if use_make:
        used_backend = "make"
        jobs = str(max(1, (os.cpu_count() or 2) // 2))
        argv = [
            toolchain.make, "-j", jobs, "all",
            f"CXX={cxxf}", f"CC={ccf}",
            f"CXXFLAGS={' '.join(cxxflags)}",
            f"CFLAGS={' '.join(cflags)}",
            f"LDFLAGS={' '.join(ldflags)}",
            f"TARGET={target_name}",
        ]
        logs.append(_display(argv))
        result = sandbox.run(argv, cwd=session_dir, timeout=BUILD_TIMEOUT)
        logs.append(result.stdout)
        exit_code = result.returncode
        timed_out = result.timed_out
        infra_failure = (
            result.timed_out
            or result.returncode not in (0, None)
            and not _looks_like_compiler_diagnostic(result.stdout)
        )
        # auto 模式下，仅当 make 基础设施失败（非编译诊断）才回退直调。
        if infra_failure and backend == "auto":
            logs.append("[builder] make 后端不可用，回退到直接调用编译器 …")
            used_backend = "direct"
            use_make = False

    if not use_make:
        used_backend = "direct"
        objs: list[str] = []
        for src in cpp_srcs:
            obj = _object_path(src)
            objs.append(obj)
            argv = [cxx, *cxxflags, "-MMD", "-MP", "-c", src, "-o", obj]
            logs.append(_display(argv))
            result = sandbox.run(argv, cwd=session_dir, timeout=BUILD_TIMEOUT)
            logs.append(result.stdout)
            if result.timed_out or result.returncode != 0:
                return {
                    "ok": False, "stage": "build", "backend": "direct",
                    "exit_code": result.returncode, "timed_out": result.timed_out,
                    "log": _join_logs(logs), "target": target_name,
                }
        for src in c_srcs:
            obj = _object_path(src)
            objs.append(obj)
            argv = [cc, *cflags, "-MMD", "-MP", "-c", src, "-o", obj]
            logs.append(_display(argv))
            result = sandbox.run(argv, cwd=session_dir, timeout=BUILD_TIMEOUT)
            logs.append(result.stdout)
            if result.timed_out or result.returncode != 0:
                return {
                    "ok": False, "stage": "build", "backend": "direct",
                    "exit_code": result.returncode, "timed_out": result.timed_out,
                    "log": _join_logs(logs), "target": target_name,
                }
        link_argv = [cxx, *cxxflags, *ldflags, "-o", target_name, *objs]
        logs.append(_display(link_argv))
        result = sandbox.run(link_argv, cwd=session_dir, timeout=BUILD_TIMEOUT)
        logs.append(result.stdout)
        exit_code = result.returncode
        timed_out = result.timed_out

    target_path = session_dir / target_name
    ok = (not timed_out) and exit_code == 0 and target_path.is_file()
    return {
        "ok": ok,
        "stage": "build",
        "backend": used_backend,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "log": _join_logs(logs),
        "target": target_name,
    }


def check_python(session_dir: Path, entry: str, sandbox: Sandbox,
                 toolchain: Toolchain, py_files: list[str] | None = None) -> dict:
    """语法检查（py_compile）。Python 解释器即当前 sys.executable。

    ``py_files`` 为本次提交的全部 .py 源文件（相对会话目录）；为空时仅检查
    入口 ``entry``，以兼容直接调用。多文件工程的辅助模块也会被编译，避免辅助
    文件的语法错误直到运行导入时才暴露。
    """
    prefix = toolchain_prefix_for_executable(toolchain.python)
    if prefix is not None and not sandbox.ensure_prefix(
            prefix, [toolchain.python, "--version"]):
        raise BuilderError("builder_toolchain_access", 503, prefix=str(prefix))
    if py_files:
        names: list[str] = []
        for name in [entry, *py_files]:
            if name and name not in names:
                names.append(name)
        names.sort()
    else:
        names = [entry]
    argv = [toolchain.python, "-m", "py_compile", *names]
    # 白名单已剥离宿主 PYTHONPYCACHEPREFIX/PYTHONPATH；py_compile 的 .pyc
    # 默认写入会话工作区内的 __pycache__（可写、不越界）。
    env = {
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
        "PYTHONNOUSERSITE": "1",
    }
    result = sandbox.run(argv, cwd=session_dir, env=env, timeout=60)
    return {
        "ok": result.returncode == 0 and not result.timed_out,
        "stage": "check",
        "backend": "python",
        "exit_code": result.returncode,
        "timed_out": result.timed_out,
        "log": _display(argv) + "\n" + result.stdout,
        "target": None,
    }


def run_program(session_dir: Path, target: str, sandbox: Sandbox, *,
                kind: str = "cpp", entry: str | None = None,
                args_text: str = "", stdin_text: str = "",
                timeout: int = RUN_TIMEOUT_DEFAULT,
                toolchain: Toolchain | None = None) -> dict:
    timeout = max(RUN_TIMEOUT_MIN, min(RUN_TIMEOUT_MAX, int(timeout or RUN_TIMEOUT_DEFAULT)))
    if kind == "python":
        if not entry:
            raise BuilderError("builder_invalid_options", 400, field="entry")
        prefix = toolchain_prefix_for_executable(toolchain.python) if toolchain else None
        python_exe = toolchain.python if toolchain else sys.executable
        if prefix is not None and not sandbox.ensure_prefix(
                prefix, [python_exe, "--version"]):
            raise BuilderError("builder_toolchain_access", 503, prefix=str(prefix))
        argv = [python_exe, entry,
                *split_args(args_text)]
        env = {
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    else:
        target_path = session_dir / target
        if not target_path.is_file():
            raise BuilderError("builder_artifact_not_found", 404, name=target)
        argv = [str(target_path.resolve()), *split_args(args_text)]
        env = None
    result = sandbox.run(
        argv, cwd=session_dir, env=env, stdin_text=stdin_text or None,
        timeout=timeout)
    return {
        "ok": result.returncode == 0 and not result.timed_out,
        "stage": "run",
        "backend": "python" if kind == "python" else "binary",
        "exit_code": result.returncode,
        "timed_out": result.timed_out,
        "killed": result.killed,
        "truncated": result.truncated,
        "log": result.stdout,
        "target": target,
    }


def _looks_like_compiler_diagnostic(log: str) -> bool:
    low = (log or "").lower()
    return "error:" in low or "错误" in log or "fatal error" in low


def _join_logs(parts: list[str]) -> str:
    text = "\n".join(p for p in parts if p)
    if len(text) > 256 * 1024:
        text = text[:256 * 1024] + "\n…[输出已截断]"
    return text
