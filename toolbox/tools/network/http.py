import socket
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import validate_timeout


def _validate_url(value: str) -> str:
    url = value.strip()
    if not url or len(url) > 2048:
        raise ToolError("invalid_http_url")
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        raise ToolError("invalid_http_url") from None
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ToolError("invalid_http_url")
    if parsed.netloc.endswith(":") or parsed.username is not None or parsed.password is not None:
        raise ToolError("invalid_http_url")
    if port is not None and not 1 <= port <= 65535:
        raise ToolError("invalid_http_url")
    return url


def _response_data(response: object) -> dict:
    headers = getattr(response, "headers")
    reason = getattr(response, "reason", "")
    return {
        "url": getattr(response, "geturl")(),
        "status_code": int(getattr(response, "getcode")()),
        "reason": str(reason or ""),
        "headers": {str(key): str(value) for key, value in headers.items()},
    }


def _run(*, url: str, timeout: int) -> ToolResult:
    url = _validate_url(url)
    timeout = validate_timeout(timeout)
    request = urllib.request.Request(
        url,
        method="GET",
        headers={"User-Agent": "ComputerToolbox/1.0"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    response = None
    try:
        response = opener.open(request, timeout=timeout)
        return {"ok": True, "data": _response_data(response)}
    except urllib.error.HTTPError as error:
        return {"ok": True, "data": _response_data(error)}
    except (socket.timeout, TimeoutError):
        raise ToolError("http_timeout") from None
    except (urllib.error.URLError, OSError):
        raise ToolError("http_request_failed") from None
    finally:
        if response is not None:
            response.close()


SPEC = ToolSpec(
    id="network.http",
    group="network",
    name_zh="HTTP GET 状态与响应头",
    name_en="HTTP GET status and headers",
    params=(
        ParamSpec("url", "string", label_zh="HTTP/HTTPS 地址", label_en="HTTP/HTTPS URL"),
        ParamSpec(
            "timeout", "int", required=False, default=5,
            label_zh="超时秒数（1～30）", label_en="Timeout in seconds (1–30)",
        ),
    ),
    run=_run,
)
