import re
from urllib.parse import parse_qsl, unquote, unquote_to_bytes, urlsplit

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec


_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*$")
_HOST_SCHEMES = frozenset({"http", "https", "ftp", "ws", "wss"})
_HEX_DIGIT = frozenset("0123456789abcdefABCDEF")


def _validate_percent_encoding(component: str) -> None:
    """先校验百分号转义语法（每个 ``%`` 后必须紧跟两位十六进制），
    再对解码得到的字节做严格 UTF-8 校验；任一不合法均抛 invalid_url。

    只校验原始组件，不在此解码，避免与后续 parse_qsl/unquote 重复解码冲突。
    """
    index = 0
    length = len(component)
    while index < length:
        if component[index] == "%":
            if (
                index + 2 >= length
                or component[index + 1] not in _HEX_DIGIT
                or component[index + 2] not in _HEX_DIGIT
            ):
                raise ToolError("invalid_url")
            index += 3
        else:
            index += 1
    try:
        unquote_to_bytes(component).decode("utf-8")
    except UnicodeDecodeError:
        raise ToolError("invalid_url") from None


def _run(*, url: str) -> ToolResult:
    try:
        parts = urlsplit(url)
        scheme = parts.scheme
        if not scheme or not _SCHEME_RE.fullmatch(scheme):
            raise ToolError("invalid_url")
        # hostname/port 对非法 IPv6 字面量和非数字端口会抛 ValueError。
        hostname = parts.hostname
        port = parts.port
        username = parts.username
        password_present = parts.password is not None
    except ValueError:
        raise ToolError("invalid_url") from None

    if scheme in _HOST_SCHEMES and not hostname:
        raise ToolError("invalid_url")

    # 收紧口径：netloc（含 userinfo/主机/端口）、path、query、fragment
    # 均不得含非法百分号转义或非法 UTF-8 百分号字节。
    for component in (parts.netloc, parts.path, parts.query, parts.fragment):
        if component:
            _validate_percent_encoding(component)

    query_params = [
        {"key": key, "value": value}
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
    ]
    return {
        "ok": True,
        "data": {
            "scheme": scheme,
            "username": username,
            "password_present": password_present,
            "hostname": hostname,
            "port": port,
            "path": parts.path,
            "path_decoded": unquote(parts.path),
            "query": parts.query,
            "fragment": parts.fragment,
            "query_params": query_params,
            "is_https": scheme == "https",
        },
    }


SPEC = ToolSpec(
    id="network.url",
    group="network",
    name_zh="URL 解析",
    name_en="URL parser",
    params=(
        ParamSpec(
            "url", "string",
            label_zh="URL 地址", label_en="URL address",
        ),
    ),
    run=_run,
)
