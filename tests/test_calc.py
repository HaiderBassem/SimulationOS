"""The calculator behind Super+A and Super+D: arithmetic only."""
import unittest

from helpers import LIB  # noqa: F401
from calc import calc


class Calc(unittest.TestCase):
    def test_sums(self):
        for expr, want in {"12*7+3": "87", "2^10": "1024", "=sqrt(2)": "1.4142135624",
                           "1,000*3": "3000", "1200*0.15": "180", "10/4": "2.5", "-3+1": "-2"}.items():
            self.assertEqual(calc(expr), want, expr)

    def test_not_sums(self):
        for expr in ("hello", "", "1/0", "True+1", "9**99999", "__import__('os')", "open('x')",
                     "(1).__class__", "[1,2]", "a=1"):
            self.assertIsNone(calc(expr), expr)


if __name__ == "__main__":
    unittest.main()
