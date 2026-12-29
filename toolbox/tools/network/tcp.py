import socket
from time import monotonic

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import validate_host, validate_port, validate_timeout


def _run(*, host: str, port: int, timeout: int) -> ToolResult:
    host = validate_host(host)
    port = validate_port(port)
    timeout = validate_timeout(timeout)
    started = monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            elapsed = round((monotonic() - started) * 1000, 3)
            return {
                "ok": True,
                "data": {
                    "host": host,
                    "port": port,
                    "open": True,
                    "status": "open",
                    "latency_ms": elapsed,
                },
            }
    except (socket.timeout, TimeoutError):
        reason = "timeout"
    except ConnectionRefusedError:
        reason = "refused"
    except socket.gaierror:
        raise ToolError("dns_not_found") from None
    except OSError:
        reason = "unreachable"
    return {
        "ok": True,
        "data": {
            "host": host,
            "port": port,
            "open": False,
            "status": reason,
            "latency_ms": round((monotonic() - started) * 1000, 3),
        },
    }


SPEC = ToolSpec(
    id="network.tcp",
    group="network",
    name_zh="TCP 端口探测",
    name_en="TCP port probe",
    params=(
        ParamSpec("host", "string", label_zh="主机名或 IP", label_en="Hostname or IP address"),
        ParamSpec("port", "int", label_zh="端口", label_en="Port"),
        ParamSpec(
            "timeout", "int", required=False, default=3,
            label_zh="超时秒数（1～30）", label_en="Timeout in seconds (1–30)",
        ),
    ),
    run=_run,
)
