"""Trivial placeholder test for the HOLMES skeleton."""

import unittest

import holmes


class TestPlaceholder(unittest.TestCase):
    def test_package_imports(self):
        self.assertIsNotNone(holmes)


if __name__ == "__main__":
    unittest.main()
