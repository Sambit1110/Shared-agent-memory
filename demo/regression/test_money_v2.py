"""Arrives a week later: gateway v2 sends amounts as strings with thousands separators."""
import unittest

from money import to_paise


class GatewayV2(unittest.TestCase):
    def test_string_amount_with_commas(self):
        self.assertEqual(to_paise("1,005.50"), 100550)
