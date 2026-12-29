import json
from functools import cache
from pathlib import Path


DEFAULT_LANG = "zh-CN"
LANGUAGES = (DEFAULT_LANG, "en")


def localize(zh: str, en: str, lang: str = DEFAULT_LANG) -> str:
    return en if lang == "en" else zh


@cache
def _catalogs() -> dict[str, dict[str, str]]:
    directory = Path(__file__).with_name("locales")
    return {
        lang: json.loads((directory / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGUAGES
    }


def translate(key: str, lang: str = DEFAULT_LANG, *, fallback: str | None = None) -> str:
    catalogs = _catalogs()
    return catalogs.get(lang, {}).get(key) or catalogs[DEFAULT_LANG].get(key, fallback or key)


def prefixed_catalog(lang: str, prefixes: tuple[str, ...]) -> dict[str, str]:
    """返回当前语言下键名以任一前缀开头的文案（供独立前端页面按需加载）。"""
    catalog = _catalogs().get(lang, {})
    return {key: value for key, value in catalog.items()
            if any(key.startswith(prefix) for prefix in prefixes)}
