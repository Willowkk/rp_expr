import unittest

from rp_expr import RpExprParser, reachable_symbols


class TestReachableSymbols(unittest.TestCase):
    def test_reachable_symbols(self):
        expr, _ = RpExprParser(window_size=8)([[0, 1] * 5, [0, 1] * 4])
        roots = [int(body[0]) for body in expr.body_rp_expr]
        left = reachable_symbols(expr, roots[0])
        right = reachable_symbols(expr, roots[1])
        self.assertIn(roots[0], left)
        self.assertIn(roots[1], right)
        self.assertNotIn(roots[1], left)


if __name__ == "__main__":
    unittest.main()
