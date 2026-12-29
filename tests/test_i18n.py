import json
import unittest
from pathlib import Path
from string import Formatter

from toolbox.i18n import LANGUAGES
from toolbox.tools import build_registry


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = Path(__file__).resolve().parents[1] / "toolbox" / "locales"
        cls.catalogs = {
            lang: json.loads((directory / f"{lang}.json").read_text(encoding="utf-8"))
            for lang in LANGUAGES
        }

    def test_keys_and_placeholders_match(self):
        def placeholders(text):
            return sorted(field for _, field, _, _ in Formatter().parse(text) if field is not None)

        chinese, english = self.catalogs["zh-CN"], self.catalogs["en"]
        self.assertEqual(chinese.keys(), english.keys())
        for key in chinese:
            with self.subTest(key=key):
                self.assertTrue(chinese[key].strip())
                self.assertTrue(english[key].strip())
                self.assertEqual(placeholders(chinese[key]), placeholders(english[key]))

    def test_builtin_groups_and_choices_need_no_fallback(self):
        registry = build_registry()
        for lang, catalog in self.catalogs.items():
            for tool in registry.list_tools(lang):
                with self.subTest(lang=lang, tool=tool["id"]):
                    self.assertEqual(tool["group_name"], catalog[f'group.{tool["group"]}'])
                    for param in tool["params"]:
                        for choice in param["choices"]:
                            self.assertEqual(param["choice_labels"][choice], catalog[f"choice.{choice}"])
