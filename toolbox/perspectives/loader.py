"""视角加载、校验与 catalog 构建。

依赖方向：``perspectives`` → ``core``（注册表/元数据序列化）+ ``i18n``。
不得 import ``web``；``core`` 也不得 import 本包。
"""

from __future__ import annotations

import json
import re
from collections import OrderedDict
from pathlib import Path
from typing import Any

from ..core.registry import ToolRegistry, tool_metadata
from ..i18n import DEFAULT_LANG, localize, translate

PROFILES_DIR = Path(__file__).with_name("profiles")

GENERAL_ID = "general"
GENERAL_ORDER = 0
SCHEMA_VERSION = 1
FALLBACK_UNLISTED_ID = "__unlisted__"

_ID_RE = re.compile(r"^[a-z][a-z0-9_-]*(?:\.[a-z0-9_-]+)*$")
_PROFILE_ID_RE = re.compile(r"^[a-z][a-z0-9_-]*$")


class ProfileError(ValueError):
    """profile JSON 缺失/损坏/schema 或覆盖校验失败（开发期 fail loud）。"""

    def __init__(self, message: str, *, source: str | None = None):
        self.source = source
        super().__init__(f"[perspectives:{source}] {message}" if source else message)


class UnknownProfileError(LookupError):
    """请求的 profile id 不存在（HTTP 层映射为 400 invalid_profile）。"""

    def __init__(self, profile_id: object):
        self.profile_id = profile_id
        super().__init__(f"unknown profile: {profile_id!r}")


# --------------------------------------------------------------------------- #
# 校验
# --------------------------------------------------------------------------- #

def _require_nonempty_str(data: dict, key: str, source: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ProfileError(f"字段 {key} 必须是非空字符串。", source=source)
    return value


def _validate_group(raw: Any, index: int, source: str) -> dict:
    if not isinstance(raw, dict):
        raise ProfileError(f"groups[{index}] 必须是对象。", source=source)
    gid = raw.get("id")
    if not isinstance(gid, str) or not _ID_RE.match(gid):
        raise ProfileError(f"groups[{index}].id 非法：{gid!r}。", source=source)
    name_zh = _require_nonempty_str(raw, "name_zh", source)
    name_en = _require_nonempty_str(raw, "name_en", source)
    collapsed = raw.get("collapsed", False)
    if not isinstance(collapsed, bool):
        raise ProfileError(f"groups[{index}].collapsed 必须是布尔值。", source=source)

    badge_zh = raw.get("badge_zh")
    badge_en = raw.get("badge_en")
    if badge_zh is None and badge_en is None:
        badge_zh = badge_en = None
    else:
        if not (isinstance(badge_zh, str) and badge_zh.strip()
                and isinstance(badge_en, str) and badge_en.strip()):
            raise ProfileError(
                f"groups[{index}] 的 badge_zh/badge_en 必须同时为非空字符串或同时省略。",
                source=source,
            )

    tools = raw.get("tools")
    if not isinstance(tools, list) or not tools:
        raise ProfileError(f"groups[{index}].tools 必须是非空数组。", source=source)
    seen = set()
    for pos, tool_id in enumerate(tools):
        if not isinstance(tool_id, str) or not _ID_RE.match(tool_id):
            raise ProfileError(
                f"groups[{index}].tools[{pos}] 不是合法工具 ID：{tool_id!r}。", source=source
            )
        if tool_id in seen:
            raise ProfileError(
                f"组 {gid} 内工具重复：{tool_id}。", source=source
            )
        seen.add(tool_id)

    return {
        "id": gid,
        "name_zh": name_zh,
        "name_en": name_en,
        "collapsed": collapsed,
        "badge_zh": badge_zh,
        "badge_en": badge_en,
        "tools": list(tools),
    }


def _validate_id_list(value: Any, key: str, source: str, *, allow_empty: bool = True) -> list[str]:
    if not isinstance(value, list):
        raise ProfileError(f"字段 {key} 必须是数组。", source=source)
    if not allow_empty and not value:
        raise ProfileError(f"字段 {key} 不能为空数组。", source=source)
    result = []
    seen = set()
    for pos, item in enumerate(value):
        if not isinstance(item, str) or not _ID_RE.match(item):
            raise ProfileError(f"{key}[{pos}] 不是合法工具 ID：{item!r}。", source=source)
        if item in seen:
            raise ProfileError(f"{key} 中工具重复：{item}。", source=source)
        seen.add(item)
        result.append(item)
    return result


def validate_profile(
    data: Any,
    *,
    source: str,
    expected_id: str | None = None,
    registry: ToolRegistry | None = None,
    require_full_coverage: bool = True,
) -> dict:
    """校验单个 profile（JSON 或合成 dict），返回规范化副本。

    传入 ``registry`` 时额外校验工具 ID 存在、hidden/组不相交、quick 合法，
    并在 ``require_full_coverage`` 下要求 59 个工具在 groups+hidden 中恰好一次。
    """
    if not isinstance(data, dict):
        raise ProfileError("profile 根节点必须是 JSON 对象。", source=source)

    version = data.get("schema_version")
    if version is not SCHEMA_VERSION:
        raise ProfileError(
            f"schema_version 必须为 {SCHEMA_VERSION}，实际为 {version!r}。", source=source
        )

    pid = data.get("id")
    if not isinstance(pid, str) or not _PROFILE_ID_RE.match(pid):
        raise ProfileError(f"id 非法：{pid!r}。", source=source)
    if expected_id is not None and pid != expected_id:
        raise ProfileError(
            f"id={pid!r} 与文件名 {expected_id!r} 不一致。", source=source
        )
    if pid == GENERAL_ID:
        raise ProfileError("general 由注册表自动生成，不得在 JSON 中声明。", source=source)

    order = data.get("order")
    # JSON 视角 order 仅允许 1–9999；0 是代码生成 general 的保留值
    # （general_profile 不经过 validate_profile，不会被此规则误伤）。
    if isinstance(order, bool) or not isinstance(order, int) or not 1 <= order <= 9999:
        raise ProfileError(f"order 必须是 1–9999 的整数（0 为代码生成的 general 保留值）：{order!r}。", source=source)

    default = data.get("default", False)
    if not isinstance(default, bool):
        raise ProfileError("default 必须是布尔值。", source=source)
    if default:
        raise ProfileError("仅自动生成的 general 允许 default=true。", source=source)

    name_zh = _require_nonempty_str(data, "name_zh", source)
    name_en = _require_nonempty_str(data, "name_en", source)
    description_zh = _require_nonempty_str(data, "description_zh", source)
    description_en = _require_nonempty_str(data, "description_en", source)

    raw_groups = data.get("groups")
    if not isinstance(raw_groups, list) or not raw_groups:
        raise ProfileError("groups 必须是非空数组。", source=source)
    groups = [_validate_group(raw, index, source) for index, raw in enumerate(raw_groups)]
    group_ids = [group["id"] for group in groups]
    if len(set(group_ids)) != len(group_ids):
        raise ProfileError("group id 在同一 profile 内必须唯一。", source=source)

    hidden = _validate_id_list(data.get("hidden", []), "hidden", source)
    quick = _validate_id_list(data.get("quick", []), "quick", source, allow_empty=False)

    unlisted_raw = data.get("unlisted_group")
    unlisted_group = None
    if unlisted_raw is not None:
        if not isinstance(unlisted_raw, dict):
            raise ProfileError("unlisted_group 必须是对象。", source=source)
        ug_id = unlisted_raw.get("id")
        if not isinstance(ug_id, str) or not _ID_RE.match(ug_id):
            raise ProfileError(f"unlisted_group.id 非法：{ug_id!r}。", source=source)
        if ug_id in group_ids:
            raise ProfileError(
                f"unlisted_group.id={ug_id} 与显式 group id 冲突。", source=source
            )
        collapsed = unlisted_raw.get("collapsed", True)
        if not isinstance(collapsed, bool):
            raise ProfileError("unlisted_group.collapsed 必须是布尔值。", source=source)
        unlisted_group = {
            "id": ug_id,
            "name_zh": _require_nonempty_str(unlisted_raw, "name_zh", source),
            "name_en": _require_nonempty_str(unlisted_raw, "name_en", source),
            "collapsed": collapsed,
        }

    profile = {
        "schema_version": SCHEMA_VERSION,
        "id": pid,
        "order": order,
        "default": False,
        "name_zh": name_zh,
        "name_en": name_en,
        "description_zh": description_zh,
        "description_en": description_en,
        "groups": groups,
        "hidden": hidden,
        "quick": quick,
        "unlisted_group": unlisted_group,
        "source": source,
    }

    if registry is not None:
        _validate_against_registry(profile, registry, source, require_full_coverage)

    return profile


def _validate_against_registry(
    profile: dict, registry: ToolRegistry, source: str, require_full_coverage: bool
) -> None:
    all_ids = [tool["id"] for tool in registry.list_tools(DEFAULT_LANG)]
    known = set(all_ids)

    group_members: list[str] = []
    for group in profile["groups"]:
        group_members.extend(group["tools"])

    unknown = sorted(set(group_members + profile["hidden"] + profile["quick"]) - known)
    if unknown:
        raise ProfileError(f"引用了注册表中不存在的工具 ID：{', '.join(unknown)}。", source=source)

    if len(group_members) != len(set(group_members)):
        dupes = sorted({tid for tid in group_members if group_members.count(tid) > 1})
        raise ProfileError(f"同一工具被分配到多个 group：{', '.join(dupes)}。", source=source)

    hidden_set = set(profile["hidden"])
    overlap = sorted(hidden_set & set(group_members))
    if overlap:
        raise ProfileError(f"hidden 工具不得同时属于任何 group：{', '.join(overlap)}。", source=source)

    quick_hidden = sorted(set(profile["quick"]) & hidden_set)
    if quick_hidden:
        raise ProfileError(f"quick 快捷工具不得 hidden：{', '.join(quick_hidden)}。", source=source)

    if require_full_coverage:
        assigned = set(group_members) | hidden_set
        missing = [tid for tid in all_ids if tid not in assigned]
        if missing:
            raise ProfileError(
                f"以下 {len(missing)} 个工具未分配到任何 group/hidden（已交付 profile 必须全量显式分配，"
                f"unlisted 仅作未来安全网）：{', '.join(missing)}。",
                source=source,
            )


# --------------------------------------------------------------------------- #
# general 自动生成
# --------------------------------------------------------------------------- #

def general_profile(registry: ToolRegistry) -> dict:
    """按注册表 canonical group 顺序生成 general 视角（零 JSON、零漂移）。"""
    tools = tool_metadata(registry, DEFAULT_LANG)
    groups: "OrderedDict[str, list[str]]" = OrderedDict()
    for tool in tools:
        groups.setdefault(tool["group"], []).append(tool["id"])

    group_defs = []
    quick = []
    for group_id, tool_ids in groups.items():
        group_defs.append(
            {
                "id": group_id,
                "name_zh": translate(f"group.{group_id}", "zh-CN"),
                "name_en": translate(f"group.{group_id}", "en"),
                "collapsed": False,
                "badge_zh": None,
                "badge_en": None,
                "tools": list(tool_ids),
            }
        )
        quick.append(tool_ids[0])

    return {
        "schema_version": SCHEMA_VERSION,
        "id": GENERAL_ID,
        "order": GENERAL_ORDER,
        "default": True,
        "name_zh": translate("perspective.general_name", "zh-CN"),
        "name_en": translate("perspective.general_name", "en"),
        "description_zh": translate("perspective.general_description", "zh-CN"),
        "description_en": translate("perspective.general_description", "en"),
        "groups": group_defs,
        "hidden": [],
        "quick": quick,
        "unlisted_group": None,
        "source": "<generated:general>",
    }


# --------------------------------------------------------------------------- #
# 发现与加载
# --------------------------------------------------------------------------- #

def load_profiles(registry: ToolRegistry | None = None) -> list[dict]:
    """自动发现 ``profiles/*.json``，校验并按 order 排序；general 始终在最前。

    传入 ``registry`` 时执行工具 ID 存在性与全量覆盖校验（服务端/测试使用）；
    不传时只做 schema 校验（便于纯结构测试），且不生成 general。
    """
    if not PROFILES_DIR.is_dir():
        raise ProfileError(f"视角目录不存在：{PROFILES_DIR}", source="loader")

    profiles: list[dict] = []
    for path in sorted(PROFILES_DIR.glob("*.json"), key=lambda item: item.name):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProfileError(
                f"JSON 解析失败：{exc.msg}（第 {exc.lineno} 行第 {exc.colno} 列）。",
                source=path.name,
            ) from exc
        profiles.append(
            validate_profile(
                raw,
                source=path.name,
                expected_id=path.stem,
                registry=registry,
            )
        )

    ids = [profile["id"] for profile in profiles]
    if len(set(ids)) != len(ids):
        raise ProfileError(f"profile id 重复：{ids}。", source="loader")
    orders = [profile["order"] for profile in profiles]
    if len(set(orders)) != len(orders):
        raise ProfileError(f"profile order 必须唯一：{orders}。", source="loader")

    profiles.sort(key=lambda item: item["order"])
    if registry is not None:
        return [general_profile(registry), *profiles]
    return profiles


def get_profile(profiles: list[dict], profile_id: object) -> dict:
    if not isinstance(profile_id, str) or not profile_id:
        raise UnknownProfileError(profile_id)
    for profile in profiles:
        if profile["id"] == profile_id:
            return profile
    raise UnknownProfileError(profile_id)


def list_profiles(profiles: list[dict]) -> list[dict]:
    """``GET /api/profiles`` 裸数组元素（严格 7 个公开字段）。"""
    return [
        {
            "id": profile["id"],
            "name_zh": profile["name_zh"],
            "name_en": profile["name_en"],
            "description_zh": profile["description_zh"],
            "description_en": profile["description_en"],
            "order": profile["order"],
            "default": profile["default"],
        }
        for profile in sorted(profiles, key=lambda item: item["order"])
    ]


# --------------------------------------------------------------------------- #
# catalog 构建（API/SSR 共用）
# --------------------------------------------------------------------------- #

def _profile_meta(profile: dict, lang: str) -> dict:
    return {
        "id": profile["id"],
        "order": profile["order"],
        "default": profile["default"],
        "name_zh": profile["name_zh"],
        "name_en": profile["name_en"],
        "description_zh": profile["description_zh"],
        "description_en": profile["description_en"],
        "name": localize(profile["name_zh"], profile["name_en"], lang),
        "description": localize(
            profile["description_zh"], profile["description_en"], lang
        ),
    }


def _group_icon(group: dict, tools_by_id: dict[str, dict]) -> str | None:
    # 组内第一个工具的 canonical group 用作 SVG 图标键（sprite 仅含 canonical 图标）。
    if group.get("tools"):
        first = tools_by_id.get(group["tools"][0])
        if first:
            return first.get("group")
    return None


def build_catalog(
    registry: ToolRegistry,
    profile_id: str,
    lang: str = DEFAULT_LANG,
    profiles: list[dict] | None = None,
) -> dict:
    """返回某视角的完整 catalog（groups/hidden/all/quick + profile 元数据）。

    工具元数据复用 ``core.registry.tool_metadata``，与 ``/api/tools`` 同构。
    """
    if profiles is None:
        profiles = load_profiles(registry)
    profile = get_profile(profiles, profile_id)

    tools = tool_metadata(registry, lang)
    tools_by_id = {tool["id"]: tool for tool in tools}
    registry_order = [tool["id"] for tool in tools]

    groups_out: list[dict] = []
    assigned: set[str] = set()
    for group in profile["groups"]:
        assigned.update(group["tools"])
        groups_out.append(
            {
                "id": group["id"],
                "name": localize(group["name_zh"], group["name_en"], lang),
                "collapsed": group["collapsed"],
                "badge": (
                    localize(group["badge_zh"], group["badge_en"], lang)
                    if group.get("badge_zh")
                    else None
                ),
                "icon": _group_icon(group, tools_by_id),
                "tools": [tools_by_id[tool_id] for tool_id in group["tools"]],
            }
        )

    hidden_set = set(profile["hidden"])
    hidden_out = [tools_by_id[tid] for tid in registry_order if tid in hidden_set]

    # 未来新工具安全网：既不在 group 也不在 hidden 的工具按注册表顺序自动收纳。
    unlisted_ids = [
        tid for tid in registry_order if tid not in assigned and tid not in hidden_set
    ]
    if unlisted_ids:
        config = profile.get("unlisted_group") or {}
        ug_id = config.get("id") or FALLBACK_UNLISTED_ID
        name_zh = config.get("name_zh") or translate(
            "perspective.unlisted_group_name", "zh-CN"
        )
        name_en = config.get("name_en") or translate(
            "perspective.unlisted_group_name", "en"
        )
        groups_out.append(
            {
                "id": ug_id,
                "name": localize(name_zh, name_en, lang),
                "collapsed": bool(config.get("collapsed", True)),
                "badge": None,
                "icon": None,
                "tools": [tools_by_id[tid] for tid in unlisted_ids],
            }
        )

    quick_out = [tools_by_id[tid] for tid in profile["quick"]]

    return {
        "profile": _profile_meta(profile, lang),
        "groups": groups_out,
        "hidden": hidden_out,
        "all": tools,
        "quick": quick_out,
    }
