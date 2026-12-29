import json
import re
from collections.abc import Mapping
from typing import get_args

from ..i18n import translate
from .model import ParamSpec, ParamType, ParamValue, ToolError, ToolFailure, ToolResult


def _convert(param: ParamSpec, value: object) -> ParamValue:
    if param.type in ("string", "text", "secret"):
        if isinstance(value, str):
            return value
        raise ToolError("invalid_text", param.key)
    if param.type == "int":
        if type(value) is int:
            return value
        if isinstance(value, str) and re.fullmatch(r"[+-]?[0-9]+", value.strip()):
            try:
                return int(value)
            except ValueError:
                pass
        raise ToolError("invalid_int", param.key)
    if param.type == "bool":
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            token = value.strip().lower()
            if token in ("true", "1", "on"):
                return True
            if token in ("false", "0", "off"):
                return False
        raise ToolError("invalid_bool", param.key)
    if isinstance(value, str) and value in param.choices:
        return value
    raise ToolError("invalid_enum", param.key)


def validate_param(param: ParamSpec) -> None:
    if param.type not in get_args(ParamType) or not isinstance(param.required, bool):
        raise ValueError(f"invalid_parameter: {param.key}")
    if (param.type == "enum") != bool(param.choices):
        raise ValueError(f"invalid_choices: {param.key}")
    if not all(isinstance(item, str) and item.strip() for item in param.choices):
        raise ValueError(f"invalid_choices: {param.key}")
    if len(set(param.choices)) != len(param.choices):
        raise ValueError(f"duplicate_choice: {param.key}")
    if param.default is not None:
        try:
            converted = _convert(param, param.default)
        except ToolError as error:
            raise ValueError(f"invalid_default: {param.key}") from error
        if type(converted) is not type(param.default):
            raise ValueError(f"invalid_default: {param.key}")


def bind_params(
    params: tuple[ParamSpec, ...], inputs: Mapping[str, object]
) -> dict[str, ParamValue | None]:
    if not isinstance(inputs, Mapping):
        raise ToolError("invalid_inputs")
    keys = {param.key for param in params}
    for key in inputs:
        if key not in keys:
            raise ToolError("unknown_parameter", key)
    values = {}
    for param in params:
        value = inputs.get(param.key)
        if param.required and (value is None or value == ""):
            raise ToolError("required", param.key)
        values[param.key] = param.default if value is None else _convert(param, value)
    return values


def failure(error: ToolError, lang: str) -> ToolFailure:
    message = translate(f"error.{error.message_key}", lang).format(field=error.field, **error.details)
    return {"ok": False, "error": {"code": error.code, "message": message}}


def valid_result(result: ToolResult) -> bool:
    if not isinstance(result, dict):
        return False
    if result.get("ok") is True and result.keys() == {"ok", "data"}:
        try:
            json.dumps(result["data"], allow_nan=False)
        except (TypeError, ValueError, RecursionError):
            return False
        return True
    if result.get("ok") is not False or result.keys() != {"ok", "error"}:
        return False
    error = result["error"]
    return (
        isinstance(error, dict)
        and error.keys() == {"code", "message"}
        and all(isinstance(value, str) and value.strip() for value in error.values())
    )
