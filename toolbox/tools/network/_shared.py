from ...core import ToolError


def validate_host(value: str) -> str:
    host = value.strip()
    if not host or len(host) > 253 or any(character.isspace() for character in host):
        raise ToolError("invalid_host")
    if "\x00" in host:
        raise ToolError("invalid_host")
    return host


def validate_port(value: int) -> int:
    if not 1 <= value <= 65535:
        raise ToolError("invalid_port")
    return value


def validate_timeout(value: int) -> int:
    if not 1 <= value <= 30:
        raise ToolError("invalid_timeout")
    return value
