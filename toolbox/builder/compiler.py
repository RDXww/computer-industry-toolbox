"""本机 C/C++/Python 工具链探测（仅标准库，缺失不抛异常）。

探测顺序：
1. 环境变量显式指定（``TOOLBOX_CXX``/``CXX``、``TOOLBOX_CC``/``CC``、
   ``TOOLBOX_MAKE``/``MAKE``）；
2. ``PATH`` 上的常见驱动名（g++/c++/clang++、mingw32-make/make/gmake）；
3. 各平台常见安装目录（Windows 下的 MinGW/MSYS2/Dev-C++/TDM-GCC 等）。

结果在进程内缓存，测试可用 :func:`reset_cache` 强制重新探测。
"""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .errors import BuilderError

# Windows 常见 MinGW 根目录（bin 目录会被逐一加入候选）。
_WIN_MINGW_ROOTS = (
    r"D:\mingw64",
    r"C:\mingw64",
    r"D:\mingw",
    r"C:\mingw",
    r"D:\msys64\mingw64",
    r"C:\msys64\mingw64",
    r"D:\msys64\ucrt64",
    r"C:\msys64\ucrt64",
    r"D:\Dev-Cpp\MinGW64",
    r"C:\Dev-Cpp\MinGW64",
    r"D:\Dev-Cpp\TDM-GCC-64",
    r"C:\Dev-Cpp\TDM-GCC-64",
    r"D:\TDM-GCC-64",
    r"C:\TDM-GCC-64",
)

_CXX_NAMES = ("g++", "c++", "clang++", "g++-14", "g++-13", "g++-12")
_CC_NAMES = ("gcc", "cc", "clang", "gcc-14", "gcc-13", "gcc-12")
_MAKE_NAMES = ("mingw32-make", "make", "gmake")


@dataclass(frozen=True)
class Toolchain:
    platform: str
    cxx: str | None
    cxx_kind: str  # gcc | clang | msvc | none
    cxx_version: str | None
    cc: str | None
    make: str | None
    make_gnu: bool
    make_version: str | None
    python: str
    python_version: str
    search_paths: tuple[str, ...] = field(default_factory=tuple)

    @property
    def available(self) -> bool:
        return self.cxx is not None

    def as_dict(self) -> dict:
        return {
            "platform": self.platform,
            "cxx": self.cxx,
            "cxx_kind": self.cxx_kind,
            "cxx_version": self.cxx_version,
            "cc": self.cc,
            "make": self.make,
            "make_gnu": self.make_gnu,
            "make_version": self.make_version,
            "python": self.python,
            "python_version": self.python_version,
            "search_paths": list(self.search_paths),
            "available": self.available,
        }


_CACHE: Toolchain | None = None


def reset_cache() -> None:
    """清除探测缓存（测试或工具链变更后调用）。"""
    global _CACHE
    _CACHE = None


def _is_windows() -> bool:
    return sys.platform == "win32"


def _exe(name: str) -> str:
    return name + (".exe" if _is_windows() and not name.lower().endswith(".exe") else "")


def _candidate_dirs() -> list[str]:
    dirs: list[str] = []
    if _is_windows():
        for root in _WIN_MINGW_ROOTS:
            dirs.append(os.path.join(root, "bin"))
        # Program Files 下的 mingw-w64 版本化目录。
        for pattern in (
            r"C:\Program Files\mingw-w64\*\mingw64\bin",
            r"C:\Program Files (x86)\mingw-w64\*\mingw64\bin",
            r"D:\Program Files\mingw-w64\*\mingw64\bin",
        ):
            dirs.extend(glob.glob(pattern))
    return [d for d in dirs if d and os.path.isdir(d)]


def _resolve(names: tuple[str, ...], env_vars: tuple[str, ...],
             extra_dirs: list[str]) -> str | None:
    # 1) 环境变量显式指定（可能是绝对路径或 PATH 上的名字）。
    for var in env_vars:
        value = os.environ.get(var)
        if not value:
            continue
        expanded = os.path.expandvars(os.path.expanduser(value))
        if os.path.isfile(expanded):
            return expanded
        found = shutil.which(expanded)
        if found:
            return found
    # 2) PATH。
    for name in names:
        found = shutil.which(_exe(name)) or shutil.which(name)
        if found:
            return found
    # 3) 常见安装目录（仅绝对路径直接命中）。
    for directory in extra_dirs:
        for name in names:
            candidate = os.path.join(directory, _exe(name))
            if os.path.isfile(candidate):
                return candidate
    return None


def _run_version(executable: str, timeout: float = 8.0) -> str | None:
    if not executable:
        return None
    kwargs: dict = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
    }
    if _is_windows():
        # 不弹控制台窗口。
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        completed = subprocess.run([executable, "--version"], **kwargs)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (completed.stdout or "").strip()
    return text.splitlines()[0].strip() if text else None


def _classify_cxx(version_line: str | None, path: str | None) -> tuple[str, str | None]:
    if not version_line:
        # 有路径但取不到版本：按文件名保守分类。
        base = os.path.basename(path or "").lower()
        if "clang" in base:
            return "clang", None
        if "cl.exe" in base or base.startswith("cl"):
            return "msvc", None
        return "gcc", None
    low = version_line.lower()
    if "clang version" in low or "clang++" in low:
        return "clang", version_line
    if "microsoft" in low or "msvc" in low:
        return "msvc", version_line
    if "g++" in low or "gcc" in low or "free software foundation" in low:
        return "gcc", version_line
    return "unknown", version_line


def _resolve_make(cxx: str | None, extra_dirs: list[str]) -> tuple[str | None, bool, str | None]:
    env = ("TOOLBOX_MAKE", "MAKE")
    make = _resolve(_MAKE_NAMES, env, extra_dirs)
    # 与 cxx 同目录的兄弟 make（MinGW 布局）。
    if make is None and cxx:
        sibling = os.path.join(os.path.dirname(cxx), _exe("mingw32-make"))
        if os.path.isfile(sibling):
            make = sibling
    if make is None:
        sibling = os.path.join(os.path.dirname(cxx), _exe("make")) if cxx else None
        if sibling and os.path.isfile(sibling):
            make = sibling
    if make is None:
        return None, False, None
    line = _run_version(make)
    is_gnu = bool(line and "gnu make" in line.lower())
    return make, is_gnu, line


def detect_toolchain(force: bool = False) -> Toolchain:
    """探测当前机器工具链；结果缓存。任何探测异常都收敛为“缺失”。"""
    global _CACHE
    if _CACHE is not None and not force:
        return _CACHE

    extra_dirs = _candidate_dirs()
    search_paths = tuple([os.path.dirname(p) for p in (os.environ.get("PATH", "").split(os.pathsep)) if p]
                         + extra_dirs)

    cxx = _resolve(_CXX_NAMES, ("TOOLBOX_CXX", "CXX"), extra_dirs)
    cc = _resolve(_CC_NAMES, ("TOOLBOX_CC", "CC"), extra_dirs)
    cxx_version = _run_version(cxx) if cxx else None
    cxx_kind, cxx_version = _classify_cxx(cxx_version, cxx)
    # 仅检测到 MSVC cl 时，本工坊不做 parity：保留信息但视为不可用。
    if cxx_kind == "msvc":
        cxx = None
        cxx_version = None
    make, make_gnu, make_version = _resolve_make(cxx, extra_dirs)

    import platform

    toolchain = Toolchain(
        platform=sys.platform,
        cxx=cxx,
        cxx_kind=cxx_kind if cxx else "none",
        cxx_version=cxx_version,
        cc=cc,
        make=make,
        make_gnu=make_gnu,
        make_version=make_version,
        python=sys.executable,
        python_version=platform.python_version(),
        search_paths=search_paths,
    )
    _CACHE = toolchain
    return toolchain


def require_cxx(toolchain: Toolchain | None = None) -> Toolchain:
    """构建前调用：缺失编译器时抛 ``builder_no_compiler``。"""
    tc = toolchain or detect_toolchain()
    if not tc.cxx:
        raise BuilderError("builder_no_compiler", 503, platform=tc.platform)
    return tc
