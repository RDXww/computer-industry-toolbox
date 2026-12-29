import unittest

from toolbox.tools import build_registry


class TextTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def calculate(self, tool, **inputs):
        result = self.registry.run(f"text.{tool}", inputs)
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def test_mixed_language_counts(self):
        data = self.calculate("stats", text="你好 Go!\r\nCan't stop\n\n𠀀\n42🙂")
        self.assertEqual(data, {
            "characters": 25, "words": 6, "lines": 5,
            "chinese_characters": 3, "chinese_words": 3, "chinese_lines": 2,
            "english_characters": 10, "english_words": 3, "english_lines": 2,
        })

    def test_blank_lines_and_non_words(self):
        data = self.calculate("stats", text="\r\n\t\n123！\n")
        self.assertEqual(data["lines"], 3)
        self.assertEqual(data["words"], 0)
        self.assertEqual(data["chinese_lines"], 0)
        self.assertEqual(data["english_lines"], 0)

    def test_empty_text(self):
        self.assertEqual(set(self.calculate("stats", text="").values()), {0})
        self.assertEqual(self.calculate("frequency", text=""), {})
        for tool in ("dedup", "sort", "case"):
            with self.subTest(tool=tool):
                self.assertEqual(self.calculate(tool, text=""), "")

    def test_frequency_order_and_case(self):
        text = "Hi中，HELLO hello hi! 中hello 123🙂"
        counts = self.calculate("frequency", text=text)
        self.assertEqual(list(counts.items()), [("hello", 3), ("hi", 2), ("中", 2)])
        self.assertEqual(sum(counts.values()), self.calculate("stats", text=text)["words"])
        counts = self.calculate("frequency", text="It’s it’s it's", case_sensitive="on")
        self.assertEqual(counts, {"It’s": 1, "it’s": 1, "it's": 1})

    def test_dedup_preserves_first_occurrence_and_spaces(self):
        text = "甲\r\n\r\n甲\r\n 甲\r\n\r\nA\r\na\r\n"
        self.assertEqual(self.calculate("dedup", text=text), "甲\r\n\r\n 甲\r\nA\r\na\r\n")
        self.assertEqual(self.calculate("dedup", text="中aa文中A", mode="character"), "中a文A")

    def test_sort_lines_and_characters(self):
        self.assertEqual(self.calculate("sort", text="b\r\n中\r\na\r\n"), "a\r\nb\r\n中\r\n")
        self.assertEqual(self.calculate("sort", text="\nb\na", reverse="true"), "b\na\n\n")
        self.assertEqual(self.calculate("sort", text="中b aa", mode="character"), " aab中")

    def test_sort_length_preserves_ties(self):
        text = "zz\n中\naa\nlong"
        self.assertEqual(self.calculate("sort", text=text, mode="length"), "中\nzz\naa\nlong")
        descending = self.calculate("sort", text=text, mode="length", reverse=True)
        self.assertEqual(descending, "long\nzz\naa\n中")

    def test_case_modes(self):
        expected = {
            "upper": "AB CD中文", "lower": "ab cd中文", "title": "Ab Cd中文",
            "capitalize": "Ab cd中文", "swapcase": "Ab CD中文",
        }
        for mode, output in expected.items():
            with self.subTest(mode=mode):
                self.assertEqual(self.calculate("case", text="aB cd中文", mode=mode), output)

    def test_diff_identical(self):
        text = "同一行\n\n同一行\n"
        self.assertEqual(self.calculate("diff", old=text, new=text), [
            {"op": "unchanged", "text": "同一行"},
            {"op": "unchanged", "text": ""},
            {"op": "unchanged", "text": "同一行"},
        ])

    def test_diff_completely_different(self):
        self.assertEqual(self.calculate("diff", old="甲\n乙", new="A\nB"), [
            {"op": "deleted", "text": "甲"},
            {"op": "deleted", "text": "乙"},
            {"op": "added", "text": "A"},
            {"op": "added", "text": "B"},
        ])

    def test_diff_empty_sides(self):
        self.assertEqual(self.calculate("diff", old="", new=""), [])
        self.assertEqual(self.calculate("diff", old="", new="a"), [{"op": "added", "text": "a"}])
        self.assertEqual(self.calculate("diff", old="\n", new=""), [{"op": "deleted", "text": ""}])

    def test_diff_replacement_and_line_endings(self):
        changes = self.calculate("diff", old="头\r\n x\r\n尾\r\n", new="头\nx\n尾")
        self.assertEqual(changes, [
            {"op": "unchanged", "text": "头"},
            {"op": "deleted", "text": " x"},
            {"op": "added", "text": "x"},
            {"op": "unchanged", "text": "尾"},
        ])

    def test_diff_reordered_and_repeated_lines_use_longest_subsequence(self):
        for old, new, length in (("ABCD", "BCDA", 3), ("ABCBDAB", "BDCABA", 4)):
            with self.subTest(old=old, new=new):
                changes = self.calculate("diff", old="\n".join(old), new="\n".join(new))
                self.assertEqual(sum(row["op"] == "unchanged" for row in changes), length)
                self.assertEqual([row["text"] for row in changes if row["op"] != "added"], list(old))
                self.assertEqual([row["text"] for row in changes if row["op"] != "deleted"], list(new))

    def test_invalid_parameters(self):
        cases = (
            ("sort", {"mode": "unknown"}, "invalid_enum"),
            ("frequency", {"case_sensitive": "maybe"}, "invalid_bool"),
            ("diff", {"old": 123}, "invalid_text"),
        )
        for tool, inputs, code in cases:
            with self.subTest(tool=tool):
                result = self.registry.run(f"text.{tool}", inputs)
                self.assertIs(result["ok"], False, result)
                self.assertEqual(result["error"]["code"], code)

    def test_bilingual_catalog(self):
        tools = [tool for tool in self.registry.list_tools() if tool["group"] == "text"]
        self.assertEqual([tool["id"] for tool in tools], [
            "text.stats", "text.frequency", "text.dedup", "text.sort", "text.case", "text.diff", "text.regex",
        ])
        for zh in tools:
            en = self.registry.get(zh["id"], "en")
            self.assertEqual(zh["group_name"], "文本分析")
            self.assertEqual(en["group_name"], "Text analysis")
            self.assertNotEqual(zh["name"], en["name"])
            for left, right in zip(zh["params"], en["params"], strict=True):
                self.assertNotEqual(left["label"], right["label"])
                for choice in left["choices"]:
                    self.assertNotEqual(left["choice_labels"][choice], right["choice_labels"][choice])
