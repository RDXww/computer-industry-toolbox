import ipaddress

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec


def _host_summary(network: ipaddress._BaseNetwork) -> tuple[int, str | None, str | None]:
    if network.version == 4:
        count = max(network.num_addresses - 2, 0)
        if not count:
            return 0, None, None
        return count, str(network.network_address + 1), str(network.broadcast_address - 1)
    if network.prefixlen == network.max_prefixlen:
        address = str(network.network_address)
        return 1, address, address
    if network.prefixlen == network.max_prefixlen - 1:
        return 2, str(network.network_address), str(network.broadcast_address)
    return network.num_addresses - 1, str(network.network_address + 1), str(network.broadcast_address)


def _run(*, cidr: str) -> ToolResult:
    value = cidr.strip()
    if not value or len(value) > 100 or "/" not in value:
        raise ToolError("invalid_cidr")
    try:
        interface = ipaddress.ip_interface(value)
    except ValueError:
        raise ToolError("invalid_cidr") from None
    network = interface.network
    host_count, first_host, last_host = _host_summary(network)
    return {
        "ok": True,
        "data": {
            "address": str(interface.ip),
            "prefix": network.prefixlen,
            "network": str(network.network_address),
            "broadcast": str(network.broadcast_address) if network.version == 4 else None,
            "netmask": str(network.netmask),
            "usable_host_count": host_count,
            "usable_range": {"first": first_host, "last": last_host},
        },
    }


SPEC = ToolSpec(
    id="network.cidr",
    group="network",
    name_zh="IP 与 CIDR 计算",
    name_en="IP and CIDR calculator",
    params=(
        ParamSpec(
            "cidr", "string", label_zh="IP/CIDR（如 192.168.1.10/24）",
            label_en="IP/CIDR (for example, 192.168.1.10/24)",
        ),
    ),
    run=_run,
)
