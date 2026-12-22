from .reachable_symbols import reachable_symbols
from .rp_expr import LetsListTokenRpExpr, TokenId


def get_unique_symbols_in_lets(
    expr: LetsListTokenRpExpr,
) -> list[set[TokenId]]:
    """Return per-sequence reachable token sets for each body in expr."""
    symbol = dict(zip(expr.symbol_token_ids, expr.symbol_token_tensors))

    root_set = set()
    for body in expr.body_rp_expr:
        tokens = body.tolist()
        if len(tokens) == 1 and int(tokens[0]) in symbol:
            root_set.add(int(tokens[0]))

    result: list[set[TokenId]] = []
    for body in expr.body_rp_expr:
        tokens = [int(token) for token in body.tolist()]
        if len(tokens) == 1 and tokens[0] in symbol:
            tokens_set = reachable_symbols(expr, tokens[0])
        else:
            tokens_set = set()
            for token in tokens:
                tokens_set |= reachable_symbols(expr, token)
        result.append(tokens_set - root_set)
    return result
