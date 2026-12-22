import unittest

from rp_expr import RpExprParser, get_unique_symbols_in_lets, reachable_symbols


class TestGetUniqueSymbolsInLets(unittest.TestCase):
    def test_returned_sets(self):
        expr, _ = RpExprParser(window_size=8)([[0, 1] * 5, [0, 1] * 4])
        sets = get_unique_symbols_in_lets(expr)
        self.assertEqual(len(sets), len(expr.body_rp_expr))
        roots = [int(body[0]) for body in expr.body_rp_expr]
        for root, symbols in zip(roots, sets):
            self.assertNotIn(root, symbols)
            self.assertEqual(symbols, reachable_symbols(expr, root) - set(roots))


if __name__ == "__main__":
    unittest.main()
