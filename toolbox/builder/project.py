"""多文件项目的校验、Makefile 生成、源码 ZIP 与示例。

所有路径均使用 POSIX 风格正斜杠（``src/a.cpp``），在 Windows 与 Linux 上
都能被 GNU Make / 编译器接受。校验刻意拒绝路径穿越、盘符、保留设备名与
仅大小写不同的重名，保证产物在不同平台解压后仍可构建。
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass

from .errors import BuilderError

MAX_FILES = 200
MAX_FILE_BYTES = 256 * 1024
MAX_TOTAL_BYTES = 4 * 1024 * 1024
MAX_NAME_LEN = 180
MAX_SEGMENT_LEN = 120

CPP_SUFFIXES = {".cpp", ".cc", ".cxx", ".c++"}
C_SUFFIXES = {".c"}
HEADER_SUFFIXES = {".h", ".hpp", ".hh", ".hxx", ".h++"}
PY_SUFFIXES = {".py"}
# 不允许作为“源码”上传的构建产物/二进制，避免把可执行文件塞进项目。
FORBIDDEN_SUFFIXES = {
    ".o", ".obj", ".exe", ".dll", ".so", ".a", ".lib", ".d", ".pyc",
    ".class", ".jar", ".wasm",
}
RESERVED_STEMS = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}
ILLEGAL_CHARS = set('<>:"|?*')
_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_TARGET_RE = re.compile(r"[^A-Za-z0-9_.-]+")
_STD_RE = re.compile(r"^c\+\+(11|14|17|20|23)$")


@dataclass(frozen=True)
class SourceFile:
    name: str
    content: str

    @property
    def size(self) -> int:
        return len(self.content.encode("utf-8"))


def _invalid(name: str, reason: str) -> BuilderError:
    return BuilderError("builder_invalid_files", 400, name=name or "", reason=reason)


def normalize_rel_path(raw: str) -> str:
    """把用户输入的相对路径归一化为正斜杠形式，并做安全校验。"""
    if not isinstance(raw, str) or not raw.strip():
        raise _invalid(str(raw), "empty_name")
    name = raw.replace("\\", "/").strip()
    if "\x00" in name or any(ord(c) < 32 for c in name):
        raise _invalid(raw, "control_char")
    if _DRIVE_RE.match(name) or name.startswith("/"):
        raise _invalid(raw, "absolute_path")
    if any(c in ILLEGAL_CHARS for c in name):
        raise _invalid(raw, "illegal_char")
    if len(name) > MAX_NAME_LEN:
        raise _invalid(raw, "name_too_long")

    parts = name.split("/")
    if any(part == "" for part in parts):
        raise _invalid(raw, "empty_segment")
    for part in parts:
        if part in (".", ".."):
            raise _invalid(raw, "parent_traversal")
        if len(part) > MAX_SEGMENT_LEN:
            raise _invalid(raw, "segment_too_long")
        stem = part.split(".", 1)[0].lower()
        if stem in RESERVED_STEMS:
            raise _invalid(raw, "reserved_name")
    if name.lower() in ("makefile", "gnumakefile"):
        raise _invalid(raw, "reserved_makefile")
    suffix = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name.rsplit("/", 1)[-1] else ""
    if suffix in FORBIDDEN_SUFFIXES:
        raise _invalid(raw, "forbidden_artifact")
    if "__pycache__" in parts:
        raise _invalid(raw, "forbidden_artifact")
    return name


def validate_files(files: object) -> list[SourceFile]:
    """校验并归一化 ``{相对路径: 文本内容}``，返回有序 SourceFile 列表。"""
    if not isinstance(files, dict):
        raise BuilderError("builder_invalid_files", 400, name="", reason="not_object")
    if not files:
        raise BuilderError("builder_no_sources", 400)
    if len(files) > MAX_FILES:
        raise BuilderError("builder_invalid_files", 400, name="", reason="too_many_files")

    normalized: dict[str, SourceFile] = {}
    total = 0
    lower_map: dict[str, str] = {}
    for raw_name, content in files.items():
        name = normalize_rel_path(raw_name)
        if not isinstance(content, str):
            raise _invalid(name, "content_not_text")
        data = content.encode("utf-8")
        if len(data) > MAX_FILE_BYTES:
            raise _invalid(name, "file_too_large")
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise BuilderError("builder_invalid_files", 400, name=name, reason="total_too_large")
        if name in normalized:
            raise _invalid(name, "duplicate_name")
        key = name.lower()
        if key in lower_map:
            raise _invalid(name, "case_collision")
        lower_map[key] = name
        normalized[name] = SourceFile(name=name, content=content)

    return [normalized[k] for k in sorted(normalized)]


def split_sources(files: list[SourceFile]) -> tuple[list[str], list[str], list[str]]:
    """返回 (cpp_srcs, c_srcs, python_srcs)。"""
    cpp, c, py = [], [], []
    for f in files:
        low = f.name.lower()
        if low.endswith(tuple(CPP_SUFFIXES)):
            cpp.append(f.name)
        elif low.endswith(tuple(C_SUFFIXES)):
            c.append(f.name)
        elif low.endswith(tuple(PY_SUFFIXES)):
            py.append(f.name)
    return cpp, c, py


def sanitize_target(target: str | None, is_windows: bool) -> str:
    raw = (target or "app").strip()
    raw = raw.replace("\\", "/").split("/")[-1]
    raw = _TARGET_RE.sub("_", raw).strip("._") or "app"
    if is_windows and not raw.lower().endswith(".exe"):
        raw += ".exe"
    return raw


def _object_path(source: str) -> str:
    return source.rsplit(".", 1)[0] + ".o"


def generate_makefile(files: list[SourceFile], *, std: str = "c++17",
                      debug: bool = True, static_link: bool = True,
                      target: str = "app", platform: str = "win32",
                      cxx: str = "g++", cc: str = "gcc") -> str:
    """生成 shell-free 配方的 GNU Makefile（对象文件与源文件同目录，无需 mkdir）。"""
    if not _STD_RE.match(std):
        raise BuilderError("builder_invalid_options", 400, field="std", value=std)
    cpp_srcs, c_srcs, _ = split_sources(files)
    if not cpp_srcs and not c_srcs:
        raise BuilderError("builder_no_sources", 400, kind="cpp")

    is_win = platform == "win32"
    target_name = sanitize_target(target, is_win)
    all_srcs = cpp_srcs + c_srcs
    objs = [_object_path(s) for s in all_srcs]
    deps = [o[:-2] + ".d" for o in objs]
    # 同一对象路径冲突（a.cpp 与 a.c）。
    if len(set(objs)) != len(objs):
        raise BuilderError("builder_invalid_files", 400, name="", reason="object_collision")

    opt = "-O2"
    if debug:
        opt += " -g"
    cxx_std = f"-std={std}"
    # 静态链接策略：Windows+gcc 默认全静态（便于拷贝到其他机器）；
    # Linux+gcc 仅静态 libgcc/libstdc++，避免全静态 glibc 的坑；clang 不加。
    ldflags = ""
    if static_link:
        if is_win:
            ldflags = "-static -static-libgcc -static-libstdc++"
        else:
            ldflags = "-static-libgcc -static-libstdc++"

    def join(items: list[str]) -> str:
        return " ".join(items)

    lines = [
        "# Auto-generated by Toolbox Builder Studio. Do not edit by hand.",
        f"CXX ?= {cxx}",
        f"CC ?= {cc}",
        f"CXXFLAGS ?= {cxx_std} -Wall -Wextra {opt}",
        f"CFLAGS ?= -std=c11 -Wall -Wextra {opt}",
        "LDFLAGS ?=",
        "LDLIBS ?=",
        f"TARGET := {target_name}",
        f"CXX_SRCS := {join(cpp_srcs)}",
        f"C_SRCS := {join(c_srcs)}",
        f"OBJS := {join(objs)}",
        f"DEPS := {join(deps)}",
        "",
        ".PHONY: all clean",
        "all: $(TARGET)",
        "",
        "$(TARGET): $(OBJS)",
        "\t$(CXX) $(CXXFLAGS) $(LDFLAGS) -o $@ $(OBJS) $(LDLIBS)",
        "",
    ]
    for suffix in (".cpp", ".cc", ".cxx", ".c++"):
        lines += [
            f"%.o: %{suffix}",
            "\t$(CXX) $(CXXFLAGS) -MMD -MP -c $< -o $@",
            "",
        ]
    lines += [
        "%.o: %.c",
        "\t$(CC) $(CFLAGS) -MMD -MP -c $< -o $@",
        "",
        "-include $(DEPS)",
        "",
        "ifeq ($(OS),Windows_NT)",
        "clean:",
        "\tdel /Q /F $(subst /,\\,$(OBJS)) $(subst /,\\,$(DEPS)) $(TARGET) 2>nul",
        "else",
        "clean:",
        "\trm -f $(OBJS) $(DEPS) $(TARGET)",
        "endif",
        "",
    ]
    return "\n".join(lines)


def build_source_zip(files: list[SourceFile], *, makefile: str | None = None) -> bytes:
    """把源码（可选含自动生成的 Makefile）打包为 ZIP 字节。"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if makefile is not None:
            zf.writestr("Makefile", makefile)
        for f in files:
            zf.writestr(f.name, f.content)
    return buffer.getvalue()


def split_args(text: str) -> list[str]:
    """引号感知的参数分词；反斜杠按 Windows 路径字面量保留。"""
    args: list[str] = []
    current: list[str] = []
    in_quotes = False
    quote_char = ""
    for ch in text or "":
        if ch in ('"', "'"):
            if in_quotes and ch == quote_char:
                in_quotes = False
            elif not in_quotes:
                in_quotes = True
                quote_char = ch
            else:
                current.append(ch)
        elif ch.isspace() and not in_quotes:
            if current:
                args.append("".join(current))
                current = []
        else:
            current.append(ch)
    if current:
        args.append("".join(current))
    return args


def sample_project(kind: str) -> dict[str, str]:
    if kind == "python":
        return {
            "main.py": (
                "from greet import greet\n\n"
                "def main():\n"
                "    name = input('Your name: ').strip() or 'Builder'\n"
                "    print(greet(name))\n\n"
                "if __name__ == '__main__':\n"
                "    main()\n"
            ),
            "greet.py": (
                "def greet(name: str) -> str:\n"
                "    return f'Hello, {name}!'\n"
            ),
        }
    return {
        "main.cpp": (
            "#include <iostream>\n"
            "#include \"add.h\"\n\n"
            "int main() {\n"
            "    int a = 0, b = 0;\n"
            "    std::cout << \"Enter two integers: \";\n"
            "    if (!(std::cin >> a >> b)) {\n"
            "        std::cout << \"No input, using 2 + 3.\\n\";\n"
            "        a = 2; b = 3;\n"
            "    }\n"
            "    std::cout << \"sum = \" << add(a, b) << \"\\n\";\n"
            "    return 0;\n"
            "}\n"
        ),
        "add.h": "#pragma once\n\nint add(int a, int b);\n",
        "add.cpp": '#include "add.h"\n\nint add(int a, int b) {\n    return a + b;\n}\n',
    }
