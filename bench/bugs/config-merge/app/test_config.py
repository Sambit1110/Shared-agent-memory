import unittest

from config import DEFAULTS, merged_config


class MergedConfig(unittest.TestCase):
    def test_top_level_override(self):
        self.assertEqual(merged_config({"retries": 5})["retries"], 5)
        self.assertEqual(merged_config({})["retries"], 3)

    def test_nested_override_does_not_leak(self):
        self.assertEqual(merged_config({"http": {"timeout": 30}})["http"]["timeout"], 30)
        self.assertEqual(merged_config({})["http"]["timeout"], 10)

    def test_custom_header_keeps_user_agent(self):
        headers = merged_config({"http": {"headers": {"X-Trace": "1"}}})["http"]["headers"]
        self.assertEqual(headers, {"User-Agent": "shop/1.0", "X-Trace": "1"})

    def test_custom_header_does_not_leak(self):
        merged_config({"http": {"headers": {"X-Trace": "1"}}})
        self.assertEqual(merged_config({})["http"]["headers"], {"User-Agent": "shop/1.0"})
        self.assertEqual(DEFAULTS["http"]["headers"], {"User-Agent": "shop/1.0"})


if __name__ == "__main__":
    unittest.main()
