import socket

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import validate_host


def _run(*, hostname: str) -> ToolResult:
    hostname = validate_host(hostname)
    try:
        results = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except (socket.gaierror, OSError, UnicodeError):
        raise ToolError("dns_not_found") from None
    addresses = sorted({result[4][0] for result in results if result[4] and result[4][0]})
    if not addresses:
        raise ToolError("dns_not_found")
    return {"ok": True, "data": {"hostname": hostname, "addresses": addresses}}


SPEC = ToolSpec(
    id="network.dns",
    group="network",
    name_zh="DNS 查询",
    name_en="DNS lookup",
    params=(
        ParamSpec("hostname", "string", label_zh="主机名", label_en="Hostname"),
    ),
    run=_run,
)
