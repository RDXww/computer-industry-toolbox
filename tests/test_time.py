import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from toolbox.tools import build_registry


class TimeTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry()

    def convert(self, tool, **params):
        result = self.registry.run(f"time.{tool}", params)
        self.assertIs(result["ok"], True, result)
        return result["data"]

    def assert_error(self, tool, code, **params):
        messages = []
        for lang in ("zh-CN", "en"):
            result = self.registry.run(f"time.{tool}", params, lang)
            self.assertIs(result["ok"], False, result)
            self.assertEqual(result["error"]["code"], code)
            messages.append(result["error"]["message"])
        self.assertNotEqual(*messages)

    def cron(self, expression, start, zone="UTC"):
        return self.convert("cron", expression=expression, start=start, timezone=zone)

    def test_utc_timestamp_round_trips(self):
        for number, unit, expected in (
            (0, "seconds", "1970-01-01 00:00:00+00:00"),
            (1704067200, "seconds", "2024-01-01 00:00:00+00:00"),
            (1704067200123, "milliseconds", "2024-01-01 00:00:00.123+00:00"),
            (-1, "milliseconds", "1969-12-31 23:59:59.999+00:00"),
            (253402300799999, "milliseconds", "9999-12-31 23:59:59.999+00:00"),
        ):
            with self.subTest(number=number):
                self.assertEqual(self.convert("timestamp", value=str(number), unit=unit), expected)
                actual = self.convert("timestamp", value=expected, mode="to_timestamp", unit=unit)
                self.assertEqual(actual, number)

    def test_local_time_in_both_units_without_explicit_offset(self):
        for unit, number in (("seconds", 1704067200), ("milliseconds", 1704067200123)):
            params = {"unit": unit, "timezone": "local"}
            local = datetime.fromtimestamp(1704067200).astimezone()
            if unit == "milliseconds":
                local = local.replace(microsecond=123000)
            expected = local.isoformat(sep=" ", timespec=unit)
            self.assertEqual(self.convert("timestamp", value=str(number), **params), expected)
            wall = local.replace(tzinfo=None).isoformat(timespec=unit)
            actual = self.convert("timestamp", value=wall, mode="to_timestamp", **params)
            self.assertEqual(actual, number)

    def test_timestamp_offset_and_subsecond_floor(self):
        params = {"mode": "to_timestamp", "timezone": "+08:00"}
        self.assertEqual(self.convert("timestamp", value="1970-01-01 08:00", **params), 0)
        self.assertEqual(self.convert("timestamp", value="1969-12-31T23:59:59.9Z", **params), -1)
        self.assertEqual(self.convert("timestamp", value="1970-01-01", mode="to_timestamp"), 0)

    def test_fixed_offset_conversion_across_year(self):
        actual = self.convert(
            "timezone", value="2024-01-01 00:30:00.09", from_tz="UTC+8", to_tz="-03:30",
        )
        self.assertEqual(actual, "2023-12-31 13:00:00.090-03:30")
        actual = self.convert("timezone", value=actual, to_tz="+05:45")
        self.assertEqual(actual, "2023-12-31 22:15:00.090+05:45")

    def test_invalid_dates_timestamps_and_zones(self):
        self.assert_error("timestamp", "invalid_timestamp", value="1.25")
        self.assert_error("timestamp", "time_out_of_range", value="253402300800")
        self.assert_error("timestamp", "invalid_enum", value="0", unit="minutes")
        for value in ("2023-02-29", "2024-01-01 24:00", "2024-01-01 12:00+00:60", "abc"):
            self.assert_error("timezone", "invalid_datetime", value=value)
        for zone in ("+24:00", "-05:60", "Not/AZone", "../UTC", ""):
            self.assert_error("timezone", "invalid_timezone", value="2024-01-01", to_tz=zone)

    def test_cron_every_fifteen_minutes_excludes_start(self):
        self.assertEqual(self.cron("*/15 * * * *", "2023-12-31 23:30"), [
            "2023-12-31 23:45:00+00:00",
            "2024-01-01 00:00:00+00:00",
            "2024-01-01 00:15:00+00:00",
            "2024-01-01 00:30:00+00:00",
            "2024-01-01 00:45:00+00:00",
        ])

    def test_cron_weekday_mornings_skip_weekend(self):
        actual = self.cron("0 9 * * 1-5", "2024-01-05 08:59:59", "+08:00")
        self.assertEqual(actual, [
            "2024-01-05 09:00:00+08:00",
            "2024-01-08 09:00:00+08:00",
            "2024-01-09 09:00:00+08:00",
            "2024-01-10 09:00:00+08:00",
            "2024-01-11 09:00:00+08:00",
        ])

    def test_cron_lists_range_steps_and_duplicate_values(self):
        actual = self.cron("35,5-35/15,5 8,10 * 1,3 *", "2024-02-29 23:59")
        self.assertEqual(actual, [
            f"2024-03-01 {clock}:00+00:00" for clock in ("08:05", "08:20", "08:35", "10:05", "10:20")
        ])

    def test_cron_sundays_and_day_of_month_are_alternatives(self):
        actual = self.cron("0 0 10 * 7", "2024-01-01")
        self.assertEqual(actual, self.cron("0 0 10 * 0", "2024-01-01"))
        self.assertEqual(actual, [f"2024-01-{day} 00:00:00+00:00" for day in ("07", 10, 14, 21, 28)])

    def test_cron_sparse_leap_days_across_century(self):
        actual = self.cron("0 0 29 2 *", "2095-01-01")
        expected = [f"{year}-02-29 00:00:00+00:00" for year in (2096, 2104, 2108, 2112, 2116)]
        self.assertEqual(actual, expected)

    def test_invalid_and_impossible_cron(self):
        for expression in (
            "* * * *", "0 * * * * *", "60 * * * *", "* 24 * * *", "* * 0 * *",
            "* * * 13 *", "* * * * 8", "*/0 * * * *", "1,,2 * * * *", "0 9 * * 5-1",
            "1-5/0 * * * *", "-1 * * * *", "1-2-3 * * * *", "*/a * * * *",
        ):
            with self.subTest(expression=expression):
                self.assert_error("cron", "invalid_cron", expression=expression)
        self.assert_error("cron", "cron_no_match", expression="0 0 30 2 *", timezone="UTC")
        self.assert_error("cron", "invalid_datetime", expression="* * * * *", start="bad")

    def test_cron_uses_current_time_if_start_is_omitted(self):
        with patch("toolbox.tools.time.cron.datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2024, 1, 1, 0, 14, 59, tzinfo=timezone.utc)
            actual = self.convert("cron", expression="*/15 * * * *", timezone="UTC")
        self.assertEqual(actual[0], "2024-01-01 00:15:00+00:00")
        self.assertEqual(len(actual), 5)

    def test_region_time_zone_and_dst_transitions(self):
        zone = "America/New_York"
        try:
            ZoneInfo(zone)
        except ZoneInfoNotFoundError:
            self.skipTest("System IANA time zone data unavailable")
        self.assert_error("timezone", "nonexistent_time", value="2024-03-10 02:30", from_tz=zone)
        actual = self.convert("timezone", value="2024-11-03 01:30", from_tz=zone, to_tz="UTC")
        self.assertEqual(actual, "2024-11-03 05:30:00+00:00")
        spring = self.cron("30 2 * * *", "2024-03-09 03:00", zone)
        self.assertEqual(spring[0], "2024-03-11 02:30:00-04:00")
        fall = self.cron("*/30 1 * * *", "2024-11-03T05:00:00Z", zone)
        self.assertEqual(fall[:3], [
            "2024-11-03 01:30:00-04:00", "2024-11-03 01:00:00-05:00", "2024-11-03 01:30:00-05:00",
        ])

    def test_bilingual_metadata(self):
        tools = [tool for tool in self.registry.list_tools() if tool["group"] == "time"]
        self.assertEqual(
            [tool["id"] for tool in tools],
            ["time.timestamp", "time.date_diff", "time.timezone", "time.cron"],
        )
        for zh in tools:
            en = self.registry.get(zh["id"], "en")
            self.assertEqual(zh["group_name"], "时间工具")
            self.assertEqual(en["group_name"], "Time tools")
            self.assertNotEqual(zh["name"], en["name"])
            for left, right in zip(zh["params"], en["params"], strict=True):
                self.assertNotEqual(left["label"], right["label"])
                for choice in left["choices"]:
                    self.assertNotEqual(left["choice_labels"][choice], right["choice_labels"][choice])
