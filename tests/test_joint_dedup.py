import unittest

from rp_expr import RpExprParser


def reachable_symbols(expr, root):
    symbol = dict(zip(expr.symbol_token_ids, expr.symbol_token_tensors))
    pending = [root]
    seen = set()
    while pending:
        token = pending.pop()
        if token in seen:
            continue
        seen.add(token)
        if token in symbol:
            pending.extend(symbol[token].tolist())
    return seen


def symbol_sets(expr):
    roots = [int(body[0]) for body in expr.body_rp_expr]
    root_set = set(roots)
    sets = [reachable_symbols(expr, root) - root_set for root in roots]
    return sets


class TestJointDedup(unittest.TestCase):
    def test_repetition_count_is_bucketed(self):
        parser = RpExprParser(window_size=8)

        def diff_size(a, b):
            expr, _ = parser([[0, 1] * a, [0, 1] * b])
            left, right = symbol_sets(expr)
            return len(left ^ right)

        self.assertEqual(diff_size(5, 4), 0)
        self.assertLess(diff_size(300, 250), diff_size(300, 1))


if __name__ == "__main__":
    unittest.main()
