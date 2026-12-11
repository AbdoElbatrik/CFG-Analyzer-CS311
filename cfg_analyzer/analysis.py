# ------------------------------------------------------------
# CFG property analysis — CLASSICAL textbook algorithms
# Finds nullable, productive, and reachable variables by simple
# fixed-point iteration (Hopcroft & Ullman style).
#
# These are NOT the paper's method. They are kept as an independent
# baseline: the pre*-based versions in applications.py must give the
# same answers, which the tests and the user interface both check.
# ------------------------------------------------------------

from cfg_analyzer.grammar import Grammar


def analyze_grammar(grammar: Grammar) -> dict:
    """Calculate nullable/productive/reachable variables and emptiness classically."""

    rules = grammar.rules
    variables = grammar.variables
    start_symbol = grammar.start

    # --------------------------------------------------------
    # 1. Nullable variables
    # A variable is nullable if it can derive the empty string.
    # --------------------------------------------------------

    nullable = set()
    changed = True

    while changed:
        changed = False

        for left_side, alternatives in rules.items():
            if left_side in nullable:
                continue

            # A production makes its left side nullable when every symbol
            # on its right side is already nullable.
            for right_side in alternatives:
                if all(symbol in nullable for symbol in right_side):
                    nullable.add(left_side)
                    changed = True
                    break

    # --------------------------------------------------------
    # 2. Productive variables
    # A variable is productive if it can derive a string of terminals.
    # --------------------------------------------------------

    productive = set()
    changed = True

    while changed:
        changed = False

        for left_side, alternatives in rules.items():
            if left_side in productive:
                continue

            for right_side in alternatives:
                # Terminals are productive immediately.
                # Variables must already be known to be productive.
                if all(
                    symbol not in variables or symbol in productive
                    for symbol in right_side
                ):
                    productive.add(left_side)
                    changed = True
                    break

    # --------------------------------------------------------
    # 3. Reachable variables
    # Start with the start symbol and follow productions.
    # --------------------------------------------------------

    reachable = {start_symbol}
    changed = True

    while changed:
        changed = False

        for left_side in list(reachable):
            for right_side in rules.get(left_side, []):
                for symbol in right_side:
                    if symbol in variables and symbol not in reachable:
                        reachable.add(symbol)
                        changed = True

    # If the start variable is not productive, no terminal string exists.
    language_is_empty = start_symbol not in productive

    return {
        "nullable": nullable,
        "productive": productive,
        "reachable": reachable,
        "empty": language_is_empty,
    }
