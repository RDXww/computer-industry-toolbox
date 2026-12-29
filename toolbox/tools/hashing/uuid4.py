import uuid

from ...core import ToolResult, ToolSpec


def _run() -> ToolResult:
    return {"ok": True, "data": str(uuid.uuid4())}


SPEC = ToolSpec("hash.uuid4", "hash", "生成 UUID v4", "Generate UUID v4", (), _run)
