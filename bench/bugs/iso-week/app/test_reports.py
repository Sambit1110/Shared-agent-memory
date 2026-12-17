import unittest
from datetime import date

from reports import orders_per_week, week_key


class WeekKey(unittest.TestCase):
    def test_mid_year(self):
        self.assertEqual(week_key(date(2024, 2, 14)), "2024-W07")

    def test_new_years_day_in_last_years_week(self):
        self.assertEqual(week_key(date(2021, 1, 1)), "2020-W53")

    def test_sunday_new_year(self):
        self.assertEqual(week_key(date(2023, 1, 1)), "2022-W52")

    def test_late_december_in_next_years_week(self):
        self.assertEqual(week_key(date(2024, 12, 30)), "2025-W01")

    def test_week_53(self):
        self.assertEqual(week_key(date(2020, 12, 31)), "2020-W53")

    def test_orders_around_new_year(self):
        days = [date(2024, 12, 28), date(2024, 12, 30), date(2025, 1, 2), date(2025, 1, 6)]
        self.assertEqual(orders_per_week(days), {"2024-W52": 1, "2025-W01": 2, "2025-W02": 1})


if __name__ == "__main__":
    unittest.main()
