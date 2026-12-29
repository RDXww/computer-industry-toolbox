from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, TypedDict


ParamType = Literal["string", "int", "bool", "enum", "text", "secret"]
ParamValue = str | int | bool


class ToolSuccess(TypedDict):
    ok: Literal[True]
    data: object


class ErrorDetail(TypedDict):
    code: str
    message: str


class ToolFailure(TypedDict):
    ok: Literal[False]
    error: ErrorDetail


ToolResult = ToolSuccess | ToolFailure


@dataclass(frozen=True)
class ParamSpec:
    key: str
    type: ParamType
    required: bool = True
    default: ParamValue | None = None
    choices: tuple[str, ...] = ()
    label_zh: str | None = None
    label_en: str | None = None

    def __post_init__(self) -> None:
        if isinstance(self.choices, str):
            raise ValueError(f"invalid_choices: {self.key}")
        object.__setattr__(self, "choices", tuple(self.choices))


@dataclass(frozen=True)
class ToolSpec:
    id: str
    group: str
    name_zh: str
    name_en: str
    params: tuple[ParamSpec, ...]
    run: Callable[..., ToolResult]

    def __post_init__(self) -> None:
        object.__setattr__(self, "params", tuple(self.params))


class ToolError(Exception):
    def __init__(self, code: str, field: str | None = None, *, message_key: str | None = None,
                 **details: str | int):
        super().__init__(code)
        self.code = code
        self.field = field
        self.message_key = message_key or code
        self.details = details
