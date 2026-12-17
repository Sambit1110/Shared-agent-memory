import unittest

from money import split_paise, to_paise


class ToPaise(unittest.TestCase):
    """Amounts as the gateway sends them (floats, in rupees)."""

    def test_upi_payment(self):
        self.assertEqual(to_paise(1.15), 115)

    def test_small_payment(self):
        self.assertEqual(to_paise(0.29), 29)

    def test_seven_paise_tip(self):
        self.assertEqual(to_paise(0.07), 7)

    def test_half_paisa_rounds_up(self):
        self.assertEqual(to_paise(1.005), 101)

    def test_gst_line(self):
        self.assertEqual(to_paise(2.675), 268)

    def test_refund_rounds_away_from_zero(self):
        self.assertEqual(to_paise(-1.005), -101)

    def test_whole_rupees(self):
        self.assertEqual(to_paise(250.0), 25000)


class SplitBill(unittest.TestCase):
    def test_parts_add_up(self):
        total = to_paise(1000.0)
        self.assertEqual(sum(split_paise(total, 3)), total)


if __name__ == "__main__":
    unittest.main()
