import json
import subprocess
import sys
from pathlib import Path

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import TEXT_PARAM


_WORKER = Path(__file__).resolve().with_name("_regex_worker.py")
_TIMEOUT_SECONDS = 1


def _run(*, pattern: str, text: str, replacement: str) -> ToolResult:
    if len(pattern) + len(text) + len(replacement) > 1_048_576:
        raise ToolError("regex_input_too_large")
    request = {"pattern": pattern, "text": text, "replacement": replacement}
    try:
        process = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(_WORKER)],
            input=json.dumps(request).encode("ascii"),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=_TIMEOUT_SECONDS,
            check=True,
        )
        response = json.loads(process.stdout)
    except subprocess.TimeoutExpired:
        raise ToolError("regex_timeout", str(_TIMEOUT_SECONDS)) from None
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError):
        raise ToolError("regex_worker_failed") from None
    if "error" in response:
        raise ToolError(response["error"])
    return {"ok": True, "data": response["data"]}


SPEC = ToolSpec(
    id="text.regex",
    group="text",
    name_zh="正则表达式测试器",
    name_en="Regular expression tester",
    params=(
        ParamSpec("pattern", "text", label_zh="正则表达式", label_en="Regular expression"),
        TEXT_PARAM,
        ParamSpec(
            "replacement", "text", required=False, default="",
            label_zh="替换模板（留空删除匹配项）", label_en="Replacement (empty removes matches)",
        ),
    ),
    run=_run,
)
