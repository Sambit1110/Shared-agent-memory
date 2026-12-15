"""Arrives a week later: amounts written in words of lakh, from a new bank's SMS format."""
import unittest
from decimal import Decimal

from inr import parse_inr


class ParseInrLakh(unittest.TestCase):
    def test_lakh_word(self):
        self.assertEqual(parse_inr("₹1.5 lakh"), Decimal("150000"))
