from collections import OrderedDict
from html import escape
from pathlib import Path
from string import Template

from ..core import ToolRegistry, tool_metadata
from ..i18n import DEFAULT_LANG, localize, translate
from ..perspectives import (
    GENERAL_ID,
    build_catalog,
    load_profiles,
)

INDEX = Path(__file__).with_name("templates") / "index.html"
BUILDER_PAGE = Path(__file__).with_name("templates") / "builder.html"


# 向后兼容：/api/tools 与 perspectives catalog 共用 core 中的同一序列化函数。
__all__ = ["tool_metadata", "render_index", "render_profile_error", "render_builder_page"]


def _control(param: dict, lang: str) -> str:
    kind = param["type"]
    attrs = f'name="{escape(param["key"])}"'
    default = param["default"]
    if kind == "bool":
        checked = " checked" if default else ""
        return f'<input type="checkbox" {attrs}{checked}>'
    if param["required"]:
        attrs += " required"
    if kind == "enum":
        options = []
        for choice in param["choices"]:
            selected = " selected" if choice == default else ""
            label = escape(param["choice_labels"][choice])
            options.append(f'<option value="{escape(choice)}"{selected}>{label}</option>')
        return f'<select {attrs}>{"".join(options)}</select>'
    if kind == "secret":
        # 密码类字段：始终以 password 控件渲染，服务端不回显默认值（secret 无默认值）；
        # 显隐按钮仅切换 type，不参与提交，aria 文案随页面语言服务端渲染。
        show_label = escape(translate("web.show_secret", lang))
        hide_label = escape(translate("web.hide_secret", lang))
        return (
            '<span class="secret-field">'
            f'<input type="password" {attrs} autocomplete="off">'
            '<button type="button" class="secret-toggle" data-toggle-secret '
            'aria-pressed="false" '
            f'aria-label="{show_label}" data-show-label="{show_label}" '
            f'data-hide-label="{hide_label}">{show_label}</button>'
            "</span>"
        )
    value = "" if default is None else escape(str(default))
    if kind == "text":
        return f'<textarea {attrs} rows="6">{value}</textarea>'
    input_type = "number" if kind == "int" else "text"
    return f'<input type="{input_type}" {attrs} value="{value}">'


def _fieldset(tool: dict, lang: str) -> str:
    fields = "\n".join(
        f'<label>{escape(param["label"])}{_control(param, lang)}</label>'
        for param in tool["params"]
    )
    return (
        f'<fieldset data-tool="{escape(tool["id"])}" hidden disabled>\n'
        f'<legend>{escape(tool["name"])}</legend>\n{fields}\n</fieldset>'
    )


def _icon(name: str) -> str:
    return f'<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#icon-{escape(name)}"/></svg>'


def _shortcut(tool: dict) -> str:
    tool_id = escape(tool["id"])
    return (
        f'<a class="shortcut" href="#{tool_id}">'
        f'<span class="tile" data-group="{escape(tool["group"])}">{_icon(tool["group"])}</span>'
        f'<strong>{escape(tool["name"])}</strong><code>{tool_id}</code>{_icon("arrow")}</a>'
    )


def _nav_link(tool: dict) -> str:
    tool_id = escape(tool["id"])
    search = " ".join((tool["id"], tool["name_zh"], tool["name_en"]))
    return (
        f'<a data-search="{escape(search)}" href="#{tool_id}">'
        f'{escape(tool["name"])}</a>'
    )


def _nav_details(group: dict, *, open_by_default: bool) -> str:
    icon = group.get("icon") or "misc"
    group_id = escape(group["id"])
    name = escape(group["name"])
    collapsed = bool(group.get("collapsed"))
    # general 保持经典首屏（全部折叠，由 JS 展开当前工具组）；专业视角按 collapsed 渲染。
    open_attr = " open" if open_by_default and not collapsed else ""
    badge = ""
    if group.get("badge"):
        badge = f'<span class="group-badge">{escape(group["badge"])}</span>'
    # 标题（图标+h2）与元数据（徽标+计数+箭头）分两个 span，窄侧栏带徽标组
    # 可把元数据整行换到第二行，避免英文长标题被压成窄列硬断词（复审 N1/N4）。
    summary_class = "group-summary has-badge" if badge else "group-summary"
    links = "\n".join(_nav_link(tool) for tool in group["tools"])
    return (
        f'<details data-group="{escape(icon)}" data-profile-group="{group_id}"{open_attr}>'
        f'<summary class="{summary_class}">'
        f'<span class="summary-title">{_icon(icon)}<h2>{name}</h2></span>'
        f'<span class="summary-meta">{badge}'
        f'<span class="group-count">{len(group["tools"])}</span>{_icon("chevron")}</span>'
        f"</summary>"
        f"{links}\n"
        "</details>"
    )


def _profile_switcher(profiles: list[dict], current_id: str, lang: str) -> str:
    options = []
    for profile in profiles:
        selected = " selected" if profile["id"] == current_id else ""
        name = localize(profile["name_zh"], profile["name_en"], lang)
        options.append(
            f'<option value="{escape(profile["id"])}"{selected}>{escape(name)}</option>'
        )
    label = escape(translate("web.profile_label", lang))
    aria = escape(translate("web.profile_switch_aria", lang))
    attrs = (
        f'data-loading="{escape(translate("web.profile_loading", lang))}" '
        f'data-failed="{escape(translate("web.profile_switch_failed", lang))}" '
        f'data-hidden-badge="{escape(translate("web.profile_hidden_badge", lang))}"'
    )
    return (
        '<div class="profile-switch">'
        f'<label for="profile-switch">{label}</label>'
        f'<select id="profile-switch" aria-label="{aria}" {attrs}>'
        f'{"".join(options)}</select>'
        '<span id="profile-status" class="profile-status" role="status" aria-live="polite"></span>'
        "</div>"
    )


def _language_href(other_lang: str, profile_id: str) -> str:
    # general 缺省不带 profile 参数，保持经典 URL 与旧测试的精确 href。
    if profile_id == GENERAL_ID:
        return f"/?lang={other_lang}"
    return f"/?lang={other_lang}&profile={escape(profile_id)}"


def _general_navigation(tools: list[dict]) -> tuple[str, str, str]:
    """general 经典渲染：直接按注册表返回顺序动态分组（与历史输出同构）。

    不依赖 profiles JSON/catalog，保证在注册表被测试替换（如单工具 patch）时
    仍能渲染；返回 (navigation_html, shortcuts_html, count)。
    """
    groups: "OrderedDict[str, list[dict]]" = OrderedDict()
    for tool in tools:
        groups.setdefault(tool["group"], []).append(tool)
    navigation = []
    for group_id, members in groups.items():
        group = {
            "id": group_id,
            "icon": group_id,
            "name": members[0]["group_name"],
            "collapsed": False,
            "badge": None,
            "tools": members,
        }
        navigation.append(_nav_details(group, open_by_default=False))
    shortcuts = "\n".join(_shortcut(members[0]) for members in groups.values())
    return "\n".join(navigation), shortcuts, str(len(tools))


def render_index(
    registry: ToolRegistry,
    lang: str,
    profile_id: str = GENERAL_ID,
    profiles: list[dict] | None = None,
) -> str:
    if profiles is None:
        profiles = load_profiles(registry)

    if profile_id == GENERAL_ID:
        # 经典全景：动态分组，不经过 profile JSON，保证 /api/tools 同源与旧体验。
        tools = tool_metadata(registry, lang)
        navigation, shortcuts, count = _general_navigation(tools)
        fieldsets = "\n".join(_fieldset(tool, lang) for tool in tools)
        catalog = None
    else:
        catalog = build_catalog(registry, profile_id, lang, profiles)
        navigation = "\n".join(
            _nav_details(group, open_by_default=True) for group in catalog["groups"]
        )
        shortcuts = "\n".join(_shortcut(tool) for tool in catalog["quick"])
        count = str(len(catalog["all"]))
        fieldsets = "\n".join(_fieldset(tool, lang) for tool in catalog["all"])

    other_lang = "en" if lang == DEFAULT_LANG else DEFAULT_LANG

    messages = {
        key: escape(translate(f"web.{key}", lang))
        for key in (
            "search", "no_matches", "guide", "run", "result", "running", "failed", "no_script",
            "elapsed", "copy", "copied", "copy_failed",
            "download", "downloaded", "download_failed",
            "local", "dark_mode", "menu", "close", "categories", "home", "quick_access",
            "search_hint", "parameters", "empty_result",
        )
    }
    return Template(INDEX.read_text(encoding="utf-8")).substitute(
        lang=escape(lang),
        title=escape(translate("app.title", lang)),
        builder_entry=escape(translate("web.builder_entry", lang)),
        other_lang=other_lang,
        switch=escape(translate("web.language_name", other_lang)),
        language_href=_language_href(other_lang, profile_id),
        profile_switcher=_profile_switcher(profiles, profile_id, lang),
        profile_notice_template=escape(translate("web.profile_hidden_notice", lang)),
        profile_view_all=escape(translate("web.profile_view_all", lang)),
        profile_hidden_results_label=escape(
            translate("web.profile_hidden_results_label", lang)
        ),
        navigation=navigation or escape(translate("catalog.empty", lang)),
        shortcuts=shortcuts,
        count=escape(translate("web.count", lang).format(count=count)),
        fieldsets=fieldsets,
        **messages,
    )


def render_profile_error(lang: str, profile_id: object) -> str:
    """未知 profile 的 400 双语错误页（HTML，与主页面共用 app.css，无内联脚本/样式）。"""
    title = escape(translate("error.invalid_profile", lang))
    home = escape(translate("web.home", lang))
    view_all = escape(translate("web.profile_view_all", lang))
    safe_id = escape(str(profile_id))
    return f"""<!doctype html>
<html lang="{escape(lang)}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <link rel="icon" type="image/svg+xml" href="/static/favicon.svg">
  <link rel="stylesheet" href="/static/app.css">
</head>
<body>
  <main class="error-page">
    <h1>{title}</h1>
    <p class="error-profile-id"><code>{safe_id}</code></p>
    <p><a class="error-action" href="/?profile={GENERAL_ID}">{view_all}</a>
       <a class="error-action" href="/">{home}</a></p>
  </main>
</body>
</html>
"""


def render_builder_page(lang: str) -> str:
    """代码工坊独立页面外壳；全部动态文案由 builder.js 经 /api/builder/strings 加载。"""
    other_lang = "en" if lang == DEFAULT_LANG else DEFAULT_LANG
    return Template(BUILDER_PAGE.read_text(encoding="utf-8")).substitute(
        lang=escape(lang),
        title=escape(translate("builder.page_title", lang)),
        other_lang=other_lang,
        lang_href=f"/builder/?lang={other_lang}",
        lang_label=escape(translate("web.language_name", other_lang)),
        back_href="/",
    )
