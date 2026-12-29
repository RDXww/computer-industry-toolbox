import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from toolbox.tools import build_registry


class RegexTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def calculate(self, **inputs):
        result = self.registry.run("text.regex", inputs)
        self.assertIs(result["ok"], True, result.get("error"))
        return result["data"]

    def assert_error(self, code, **inputs):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run("text.regex", inputs, lang)
            self.assertIs(result["ok"], False)
            self.assertEqual(result["error"]["code"], code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def test_all_matches_groups_and_replacement(self):
        data = self.calculate(
            pattern=r"(?P<name>\w+)=(\d+)", text="🙂甲=12\n乙=3", replacement=r"\2:\g<name>",
        )
        self.assertIs(data["matched"], True)
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["matches"], [
            {"text": "甲=12", "start": 1, "end": 5, "groups": ["甲", "12"], "named_groups": {"name": "甲"}},
            {"text": "乙=3", "start": 6, "end": 9, "groups": ["乙", "3"], "named_groups": {"name": "乙"}},
        ])
        self.assertEqual(data["replacement_preview"], "🙂12:甲\n3:乙")

    def test_optional_group_and_inline_flags(self):
        data = self.calculate(pattern=r"(?im)^(?P<prefix>a)?b", text="B\nab", replacement=r"[\1]")
        self.assertEqual(data["matches"][0]["groups"], [None])
        self.assertEqual(data["matches"][0]["named_groups"], {"prefix": None})
        self.assertEqual(data["replacement_preview"], "[]\n[a]")

    def test_no_match_preserves_text(self):
        data = self.calculate(pattern=r"\d+", text="中文", replacement="X")
        self.assertEqual(data, {
            "matched": False, "count": 0, "matches": [], "replacement_preview": "中文",
        })

    def test_zero_width_and_empty_input(self):
        data = self.calculate(pattern=r"(?=a)", text="aa", replacement="!")
        self.assertEqual([(row["start"], row["end"]) for row in data["matches"]], [(0, 0), (1, 1)])
        self.assertEqual(data["replacement_preview"], "!a!a")
        self.assertEqual(self.calculate(pattern="^$", text="", replacement="空")["replacement_preview"], "空")

    def test_invalid_pattern_and_replacement(self):
        self.assert_error("required", text="abc")
        self.assert_error("invalid_regex", pattern="(", text="abc")
        self.assert_error("invalid_regex_replacement", pattern="(a)", text="abc", replacement=r"\2")
        self.assert_error("invalid_regex_replacement", pattern="x", text="abc", replacement=r"\g<missing>")

    def test_size_limits_reject_instead_of_truncating(self):
        self.assert_error("regex_input_too_large", pattern="a", text="a" * 1_048_576)
        self.assert_error("regex_result_too_large", pattern="a", text="a" * 100, replacement="b" * 50_000)

    def test_worker_failure_does_not_fall_back_to_host(self):
        with patch("toolbox.tools.text.regex.subprocess.run", side_effect=OSError):
            self.assert_error("regex_worker_failed", pattern="a", text="a")

    def test_real_catastrophic_backtracking_times_out_and_recovers(self):
        inputs = {"pattern": "(a+)+$", "text": "a" * 30 + "!"}
        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(self.registry.run, "text.regex", inputs)
            result = future.result(timeout=5)
        self.assertLess(time.monotonic() - started, 5)
        self.assertIs(result["ok"], False)
        self.assertEqual(result["error"]["code"], "regex_timeout")
        recovered = self.calculate(pattern=r"\d+", text="a123b")
        self.assertEqual(recovered["replacement_preview"], "ab")
