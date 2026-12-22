import typing as t

from .get_unique_symbols_in_lets import get_unique_symbols_in_lets
from .rp_expr_parser import RpExprParser


def get_deduped_structural_diff(
    a: list[int],
    b: list[int],
) -> t.Optional[float]:
    """Return |A Δ B| / |A ∪ B| over deduplicated symbol sets of two sequences.

    Returns None when both input sequences are empty.
    """
    if not a and not b:
        return None
    if not a or not b:
        return 1.0

    parser = RpExprParser(window_size=8, fold_policy="default")
    expr, _ = parser([a, b])
    left, right = get_unique_symbols_in_lets(expr)
    union = left | right
    if not union:
        return None
    return len(left ^ right) / len(union)
