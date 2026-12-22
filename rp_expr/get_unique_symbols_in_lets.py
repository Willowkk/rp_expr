from .reachable_symbols import reachable_symbols
from .rp_expr import LetsListTokenRpExpr, TokenId


def get_unique_symbols_in_lets(
    expr: LetsListTokenRpExpr,
) -> list[set[TokenId]]:
    """Return per-sequence reachable token sets with root tokens excluded."""
    roots = [int(body[0]) for body in expr.body_rp_expr]
    root_set = set(roots)
    return [reachable_symbols(expr, root) - root_set for root in roots]
