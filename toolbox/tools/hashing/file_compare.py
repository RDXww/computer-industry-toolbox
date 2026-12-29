import hashlib
from binascii import crc32
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from stat import S_ISREG

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import ALGORITHM_PARAM


_CHUNK_SIZE = 256 * 1024


class _Crc32Digest:
    def __init__(self):
        self._value = 0

    def update(self, chunk: bytes) -> None:
        self._value = crc32(chunk, self._value)

    def hexdigest(self) -> str:
        return f"{self._value:08x}"


def _new_digest(algorithm: str):
    if algorithm == "crc32":
        return _Crc32Digest()
    try:
        return hashlib.new(algorithm)
    except ValueError:
        raise ToolError("digest_unavailable", algorithm) from None


def _open_regular(path_text: str, field: str, stack: ExitStack):
    path = Path(path_text)
    try:
        mode = path.stat().st_mode
    except (FileNotFoundError, NotADirectoryError):
        raise ToolError("file_not_found", field) from None
    except PermissionError:
        raise ToolError("file_permission_denied", field) from None
    except OSError:
        raise ToolError("file_read_error", field) from None
    if not S_ISREG(mode):
        raise ToolError("not_regular_file", field)
    try:
        return stack.enter_context(path.open("rb"))
    except (FileNotFoundError, NotADirectoryError):
        raise ToolError("file_not_found", field) from None
    except PermissionError:
        raise ToolError("file_permission_denied", field) from None
    except OSError:
        raise ToolError("file_read_error", field) from None


def _run(*, path_a: str, path_b: str, algorithm: str) -> ToolResult:
    digest_a = _new_digest(algorithm)
    digest_b = _new_digest(algorithm)
    size_a = 0
    size_b = 0
    first_difference = None

    with ExitStack() as stack:
        stream_a = _open_regular(path_a, "path_a", stack)
        stream_b = _open_regular(path_b, "path_b", stack)
        while True:
            try:
                chunk_a = stream_a.read(_CHUNK_SIZE)
            except OSError:
                raise ToolError("file_read_error", "path_a") from None
            try:
                chunk_b = stream_b.read(_CHUNK_SIZE)
            except OSError:
                raise ToolError("file_read_error", "path_b") from None
            if not chunk_a and not chunk_b:
                break

            offset_a = size_a
            offset_b = size_b
            size_a += len(chunk_a)
            size_b += len(chunk_b)
            digest_a.update(chunk_a)
            digest_b.update(chunk_b)

            if first_difference is None:
                common = min(len(chunk_a), len(chunk_b))
                if chunk_a[:common] != chunk_b[:common]:
                    for index in range(common):
                        if chunk_a[index] != chunk_b[index]:
                            first_difference = offset_a + index
                            break
                elif len(chunk_a) != len(chunk_b):
                    # 较短的一块先到 EOF，差异位置即较短文件的当前末尾。
                    first_difference = min(size_a, size_b)

    identical = first_difference is None and size_a == size_b
    return {
        "ok": True,
        "data": {
            "identical": identical,
            "size_a": size_a,
            "size_b": size_b,
            "algorithm": algorithm,
            "hash_a": digest_a.hexdigest(),
            "hash_b": digest_b.hexdigest(),
            "first_difference_offset": first_difference,
        },
    }


SPEC = ToolSpec(
    id="hash.compare",
    group="hash",
    name_zh="两个文件比对",
    name_en="Compare two files",
    params=(
        ParamSpec(
            "path_a", "string",
            label_zh="文件 A 路径", label_en="File A path",
        ),
        ParamSpec(
            "path_b", "string",
            label_zh="文件 B 路径", label_en="File B path",
        ),
        replace(ALGORITHM_PARAM, choices=(*ALGORITHM_PARAM.choices, "crc32")),
    ),
    run=_run,
)
