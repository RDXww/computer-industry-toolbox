from dataclasses import replace
from pathlib import Path
from stat import S_ISREG

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import ALGORITHM_PARAM, digest_hex


_CHUNK_SIZE = 256 * 1024


def _run(*, path: str, algorithm: str) -> ToolResult:
    file = Path(path)
    try:
        if not S_ISREG(file.stat().st_mode):
            raise ToolError("not_regular_file", "path")
        with file.open("rb") as stream:
            chunks = iter(lambda: stream.read(_CHUNK_SIZE), b"")
            result = digest_hex(algorithm, chunks)
    except ToolError:
        raise
    except (FileNotFoundError, NotADirectoryError):
        raise ToolError("file_not_found", "path") from None
    except PermissionError:
        raise ToolError("file_permission_denied", "path") from None
    except (OSError, ValueError):
        raise ToolError("file_read_error", "path") from None
    return {"ok": True, "data": result}


SPEC = ToolSpec(
    id="hash.file",
    group="hash",
    name_zh="文件哈希",
    name_en="File hash",
    params=(
        ParamSpec("path", "string", label_zh="文件路径", label_en="File path"),
        replace(ALGORITHM_PARAM, choices=(*ALGORITHM_PARAM.choices, "crc32")),
    ),
    run=_run,
)
