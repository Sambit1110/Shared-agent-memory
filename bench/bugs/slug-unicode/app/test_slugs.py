import unittest

from slugs import slugify


class Slugify(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(slugify("Hello World"), "hello-world")

    def test_accents(self):
        self.assertEqual(slugify("Crème Brûlée"), "creme-brulee")

    def test_german_sharp_s(self):
        self.assertEqual(slugify("Straße 12"), "strasse-12")

    def test_ligature(self):
        self.assertEqual(slugify("\ufb01ne Dining"), "fine-dining")

    def test_punctuation_and_spaces(self):
        self.assertEqual(slugify("  Ünïcode_Test!! "), "unicode-test")


if __name__ == "__main__":
    unittest.main()
