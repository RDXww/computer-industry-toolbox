import unittest

from toolbox.tools import build_registry


def weighted_seconds(parts):
    return (
        parts["days"] * 86400
        + parts["hours"] * 3600
        + parts["minutes"] * 60
        + parts["seconds"]
    )


class DateDiffTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def diff(self, start, end, timezone="UTC", lang="zh-CN"):
        result = self.registry.run(
            "time.date_diff",
            {"start": start, "end": end, "timezone": timezone},
            lang,
        )
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, code, **params):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run("time.date_diff", params, lang)
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["error"]["code"], code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def test_two_hours_thirty_minutes(self):
        data = self.diff("2024-01-01 10:00:00", "2024-01-01 12:30:00")
        self.assertEqual(data["direction"], "forward")
        self.assertEqual(data["seconds"], 9000)
        self.assertEqual(data["total_seconds"], 9000)
        # 整秒差值的 total_seconds 必须是 int，而不是 9000.0。
        self.assertIs(type(data["total_seconds"]), int)
        self.assertEqual(data["milliseconds"], 9000000)
        self.assertEqual(data["total_milliseconds"], 9000000)
        self.assertIs(type(data["total_milliseconds"]), int)
        self.assertEqual(data["days"], 0)
        self.assertEqual(data["breakdown"], {
            "days": 0, "hours": 2, "minutes": 30, "seconds": 0,
        })
        self.assertEqual(data["breakdown_signed"], {
            "days": 0, "hours": 2, "minutes": 30, "seconds": 0,
        })
        self.assertEqual(data["start_iso"], "2024-01-01T10:00:00+00:00")
        self.assertEqual(data["end_iso"], "2024-01-01T12:30:00+00:00")

    def test_date_only_cross_day(self):
        data = self.diff("2024-01-01", "2024-01-02", timezone="+08:00")
        self.assertEqual(data["seconds"], 86400)
        self.assertEqual(data["days"], 1)
        self.assertEqual(data["breakdown"]["days"], 1)
        self.assertEqual(data["breakdown_signed"]["days"], 1)

    def test_backward_direction_and_signed_components(self):
        data = self.diff("2024-01-01 12:30:00", "2024-01-01 10:00:00")
        self.assertEqual(data["direction"], "backward")
        self.assertEqual(data["seconds"], -9000)
        self.assertEqual(data["milliseconds"], -9000000)
        self.assertEqual(data["breakdown"], {
            "days": 0, "hours": 2, "minutes": 30, "seconds": 0,
        })
        self.assertEqual(data["breakdown_signed"], {
            "days": 0, "hours": -2, "minutes": -30, "seconds": 0,
        })
        self.assertEqual(weighted_seconds(data["breakdown_signed"]), data["seconds"])

    def test_equal_moments(self):
        data = self.diff("2024-01-01T10:00:00Z", "2024-01-01T10:00:00+00:00")
        self.assertEqual(data["direction"], "equal")
        self.assertEqual(data["seconds"], 0)
        self.assertEqual(data["milliseconds"], 0)
        self.assertEqual(data["breakdown"], {"days": 0, "hours": 0, "minutes": 0, "seconds": 0})

    def test_explicit_offsets_are_converted_to_utc(self):
        # 10:00Z 与 12:00+01:00（=11:00Z）相差 1 小时。
        data = self.diff("2024-01-01T10:00:00Z", "2024-01-01T12:00:00+01:00")
        self.assertEqual(data["seconds"], 3600)

    def test_millisecond_precision_floor(self):
        data = self.diff("2024-01-01 10:00:00.500", "2024-01-01 10:00:01.250")
        # 0.750 秒向下取整为 0 整秒，亚秒保留在 milliseconds。
        self.assertEqual(data["seconds"], 0)
        self.assertEqual(data["milliseconds"], 750)
        # F-M3：total_seconds 为精确总量（含亚秒），total_milliseconds 为毫秒总量（向下取整）。
        self.assertEqual(data["total_seconds"], 0.75)
        self.assertIs(type(data["total_seconds"]), float)
        self.assertEqual(data["total_milliseconds"], 750)
        self.assertEqual(data["breakdown"], {
            "days": 0, "hours": 0, "minutes": 0, "seconds": 0,
        })
        self.assertEqual(weighted_seconds(data["breakdown"]), abs(data["seconds"]))

    def test_negative_subsecond_floor_is_self_consistent(self):
        data = self.diff("2024-01-01 10:00:01.250", "2024-01-01 10:00:00.500")
        self.assertEqual(data["direction"], "backward")
        self.assertEqual(data["seconds"], -1)
        self.assertEqual(data["milliseconds"], -750)
        # 负亚秒精确总量为 -0.75（不是 floor 秒别名 -1）。
        self.assertEqual(data["total_seconds"], -0.75)
        self.assertIs(type(data["total_seconds"]), float)
        self.assertEqual(data["total_milliseconds"], -750)
        self.assertEqual(data["breakdown_signed"]["seconds"], -1)
        self.assertEqual(weighted_seconds(data["breakdown_signed"]), data["seconds"])
        self.assertEqual(weighted_seconds(data["breakdown"]), abs(data["seconds"]))

    def test_negative_fixed_vectors_breakdown_weighted_sum(self):
        # 多组含负数固定用例：breakdown_signed 加权和必须等于 floor 秒 seconds。
        cases = (
            ("2024-01-02T00:00:00+00:00", "2024-01-01T00:00:00+00:00", -86400),
            ("2024-01-01T01:00:00+00:00", "2024-01-01T00:00:00+00:00", -3600),
            ("2024-01-01T00:15:00+00:00", "2024-01-01T00:00:00+00:00", -900),
            ("2024-01-02T01:00:00+00:00", "2024-01-01T00:00:00+00:00", -90000),
            ("2024-01-01T00:00:00.000+00:00", "2024-01-01T00:00:01.250+00:00", 1),
        )
        for start, end, expected_seconds in cases:
            with self.subTest(start=start, end=end):
                data = self.diff(start, end)
                self.assertEqual(data["seconds"], expected_seconds)
                self.assertEqual(
                    weighted_seconds(data["breakdown_signed"]), data["seconds"]
                )
                self.assertEqual(
                    weighted_seconds(data["breakdown"]), abs(data["seconds"])
                )

    def test_fixed_offset_timezone_without_zone_data(self):
        data = self.diff(
            "2024-01-01 08:00:00", "2024-01-01 08:30:00", timezone="+05:45"
        )
        self.assertEqual(data["seconds"], 1800)

    def test_invalid_inputs(self):
        self.assert_error(
            "invalid_datetime", start="not-a-date", end="2024-01-01", timezone="UTC"
        )
        self.assert_error(
            "invalid_datetime", start="2024-01-01", end="2024-13-40", timezone="UTC"
        )
        self.assert_error(
            "invalid_timezone",
            start="2024-01-01", end="2024-01-02", timezone="Not/AZone",
        )

    def test_nonexistent_wall_time(self):
        # 2024-03-10 02:30 在 America/New_York 春令时跳时中不存在。
        result = self.registry.run(
            "time.date_diff",
            {
                "start": "2024-03-10 02:30:00",
                "end": "2024-03-10 03:30:00",
                "timezone": "America/New_York",
            },
        )
        if not result["ok"] and result["error"]["code"] == "invalid_timezone":
            self.skipTest("IANA timezone data unavailable")
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"]["code"], "nonexistent_time")

    def test_bilingual_metadata(self):
        for lang in ("zh-CN", "en"):
            tool = self.registry.get("time.date_diff", lang)
            self.assertEqual(tool["group"], "time")
            keys = [p["key"] for p in tool["params"]]
            self.assertEqual(keys, ["start", "end", "timezone"])
            tz_param = tool["params"][2]
            self.assertEqual(tz_param["default"], "local")
            self.assertTrue(tz_param["label"])
        zh = self.registry.get("time.date_diff", "zh-CN")
        en = self.registry.get("time.date_diff", "en")
        self.assertNotEqual(zh["name"], en["name"])
        self.assertNotEqual(zh["params"][2]["label"], en["params"][2]["label"])
