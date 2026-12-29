import re
from collections.abc import Iterable, Mapping

from ..i18n import DEFAULT_LANG, localize, translate
from .model import ToolError, ToolResult, ToolSpec
from .protocol import bind_params, failure, valid_result, validate_param


def _nonempty(*values: str | None) -> bool:
    return all(isinstance(value, str) and value.strip() for value in values)


class ToolRegistry:
    def __init__(self, specs: Iterable[ToolSpec] = ()):
        self._specs: dict[str, ToolSpec] = {}
        for spec in specs:
            if not re.fullmatch(r"[a-z][a-z0-9_-]*(?:\.[a-z0-9_-]+)*", spec.id):
                raise ValueError(f"invalid_tool_id: {spec.id!r}")
            if spec.id in self._specs:
                raise ValueError(f"duplicate_tool_id: {spec.id}")
            if not _nonempty(spec.group, spec.name_zh, spec.name_en) or not callable(spec.run):
                raise ValueError(f"invalid_tool_spec: {spec.id}")
            keys = set()
            for param in spec.params:
                if not _nonempty(param.key):
                    raise ValueError(f"invalid_parameter: {spec.id}")
                if param.label_zh is not None or param.label_en is not None:
                    if not _nonempty(param.label_zh, param.label_en):
                        raise ValueError(f"invalid_label: {spec.id}.{param.key}")
                if param.key in keys:
                    raise ValueError(f"duplicate_parameter: {spec.id}.{param.key}")
                validate_param(param)
                keys.add(param.key)
            self._specs[spec.id] = spec

    def _lookup(self, tool_id: str) -> ToolSpec:
        try:
            return self._specs[tool_id]
        except KeyError:
            raise ToolError("unknown_tool") from None

    def list_tools(self, lang: str = DEFAULT_LANG) -> list[dict]:
        return [self.get(tool_id, lang) for tool_id in self._specs]

    def get(self, tool_id: str, lang: str = DEFAULT_LANG) -> dict:
        spec = self._lookup(tool_id)
        return {
            "id": spec.id,
            "group": spec.group,
            "group_name": translate(f"group.{spec.group}", lang),
            "name": localize(spec.name_zh, spec.name_en, lang),
            "params": [
                {
                    "key": param.key,
                    "type": param.type,
                    "label": localize(param.label_zh, param.label_en, lang)
                    if param.label_zh and param.label_en
                    else translate("param.label", lang).format(key=param.key),
                    "required": param.required,
                    "default": param.default,
                    "choices": list(param.choices),
                    "choice_labels": {
                        choice: translate(f"choice.{choice}", lang, fallback=choice)
                        for choice in param.choices
                    },
                }
                for param in spec.params
            ],
        }

    def run(
        self, tool_id: str, inputs: Mapping[str, object], lang: str = DEFAULT_LANG
    ) -> ToolResult:
        try:
            spec = self._lookup(tool_id)
            kwargs = bind_params(spec.params, inputs)
            result = spec.run(**kwargs)
            if valid_result(result):
                return result
        except ToolError as error:
            return failure(error, lang)
        except (Exception, SystemExit):
            return failure(ToolError("internal_error"), lang)
        return failure(ToolError("invalid_result"), lang)


def tool_metadata(registry: ToolRegistry, lang: str = DEFAULT_LANG) -> list[dict]:
    """``/api/tools`` 与 perspectives catalog 共用的唯一工具元数据序列化函数。

    在 ``registry.list_tools`` 的本地化字典上补齐 ``name_zh``/``name_en`` 双语字段，
    保证投影层与 /api/tools 输出同构，禁止另写一套字段。
    """
    tools = registry.list_tools(lang)
    other_lang = "en" if lang == DEFAULT_LANG else DEFAULT_LANG
    for tool in tools:
        other_name = registry.get(tool["id"], other_lang)["name"]
        tool["name_zh"] = tool["name"] if lang == DEFAULT_LANG else other_name
        tool["name_en"] = tool["name"] if lang == "en" else other_name
    return tools
