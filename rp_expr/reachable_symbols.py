import typing as t

from .rp_expr import LetsListTokenRpExpr, TokenId


def reachable_symbols(
    expr: LetsListTokenRpExpr,
    root: TokenId,
) -> t.Set[TokenId]:
    """Return all TokenIds reachable from a sequence root in the symbol DAG."""
    symbol = dict(zip(expr.symbol_token_ids, expr.symbol_token_tensors))
    pending = [root]
    seen: t.Set[TokenId] = set()
    while pending:
        token = pending.pop()
        if token in seen:
            continue
        seen.add(token)
        if token in symbol:
            pending.extend(symbol[token].tolist())
    return seen
