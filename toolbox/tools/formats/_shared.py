import json
import re
from io import StringIO

from ...core import ToolError


_SURROGATE = re.compile(r"[\ud800-\udfff]")


def check_unicode(text: str) -> None:
    if not text.isascii() and _SURROGATE.search(text):
        raise ToolError("invalid_unicode_text")


class FormatOutput(StringIO):
    def write(self, text: str) -> int:
        if self.tell() + len(text) > 32 * 1024 * 1024:
            raise ToolError("format_output_too_large")
        return super().write(text)


def invalid_json(error: json.JSONDecodeError) -> ToolError:
    return ToolError("invalid_json", f"{error.lineno}:{error.colno}")


def reject_constant(token: str) -> None:
    raise ToolError("invalid_json_constant", token)
