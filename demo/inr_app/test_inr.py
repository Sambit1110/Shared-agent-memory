import unittest
from decimal import Decimal

from inr import parse_inr


class ParseInr(unittest.TestCase):
    def test_lakh_grouping_with_rupee_sign(self):
        self.assertEqual(parse_inr("₹1,23,456.50"), Decimal("123456.50"))

    def test_refund_is_negative(self):
        self.assertEqual(parse_inr("-₹50"), Decimal("-50"))

    def test_nbsp_from_bank_sms(self):
        self.assertEqual(parse_inr("₹ 2,50,000"), Decimal("250000"))

    def test_rs_prefix(self):
        self.assertEqual(parse_inr("Rs. 99.99"), Decimal("99.99"))


if __name__ == "__main__":
    unittest.main()
