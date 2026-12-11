# ------------------------------------------------------------
# Conversion to EXTENDED Chomsky normal form
#
# Section 4 of the paper: the efficient algorithm works on grammars
# whose productions all have one of the forms
#
#       A -> B C      A -> a      A -> B      A -> ε
#
# Because unit productions (A -> B) and ε-productions are ALLOWED,
# we do not need the usual (more expensive) "remove ε / remove unit"
# steps of textbook CNF. Only two simple transformations are needed:
#
#   1. Terminal lifting: in every right side of length >= 2, replace
#      each terminal a by a fresh variable T_a with production T_a -> a.
#   2. Binarisation: replace A -> X1 X2 ... Xk (k >= 3) by
#      A -> X1 A_1,  A_1 -> X2 A_2,  ...,  A_{k-2} -> X_{k-1} X_k.
#
# Both steps add at most a linear number of new productions, which is
# the "linear time, linear growth" remark in Section 4.
#
# The fresh variables are recorded as "helper variables" so that
# results can be translated back to the user's original grammar.
# ------------------------------------------------------------

from __future__ import annotations

from dataclasses import dataclass

from cfg_analyzer.grammar import Grammar, RightSide


@dataclass
class CNFConversion:
    """
    The result of converting a grammar to extended CNF.

    original  the user's grammar
    grammar   an equivalent grammar in extended CNF
    helpers   the fresh variables introduced by the conversion
    """

    original: Grammar
    grammar: Grammar
    helpers: set[str]


def _fresh_name(base: str, used: set[str]) -> str:
    """Return `base`, or `base'`, `base''`, ... — the first name not in `used`."""
    name = base
    while name in used:
        name += "'"
    used.add(name)
    return name


def to_extended_cnf(grammar: Grammar) -> CNFConversion:
    """
    Convert `grammar` into an equivalent grammar in extended CNF.

    The language is unchanged, and for every string α over the ORIGINAL
    symbols, α ⇒* β in the new grammar (β over original symbols) iff
    α ⇒* β in the original grammar. So pre* questions about original
    variables have the same answers in both grammars.
    """
    variables = grammar.variables
    used_names = set(grammar.variables) | set(grammar.terminals)
    helpers: set[str] = set()

    new_rules: dict[str, list[RightSide]] = {}

    def add_rule(left_side: str, right_side: RightSide) -> None:
        """Append a production, ignoring exact duplicates."""
        alternatives = new_rules.setdefault(left_side, [])
        if right_side not in alternatives:
            alternatives.append(right_side)

    # Step 1 helper: one shared variable T_a -> a per terminal a.
    terminal_helper: dict[str, str] = {}

    def lift(symbol: str) -> str:
        """Return the symbol itself if it is a variable, otherwise its T_a helper."""
        if symbol in variables:
            return symbol
        if symbol not in terminal_helper:
            helper = _fresh_name(f"T_{symbol}", used_names)
            terminal_helper[symbol] = helper
            helpers.add(helper)
        return terminal_helper[symbol]

    # Make sure every original variable keeps its place (and the start symbol
    # stays first), even before helper rules are appended.
    for left_side in grammar.rules:
        new_rules.setdefault(left_side, [])

    for left_side, right_side in grammar.productions():
        # Forms that are already allowed: ε, a single terminal, a single variable.
        if len(right_side) <= 1:
            add_rule(left_side, right_side)
            continue

        # Step 1: terminal lifting for right sides of length >= 2.
        lifted = [lift(symbol) for symbol in right_side]

        # Step 2: binarisation. Peel off one symbol at a time.
        current = left_side
        counter = 1
        while len(lifted) > 2:
            helper = _fresh_name(f"{left_side}_{counter}", used_names)
            helpers.add(helper)
            counter += 1
            add_rule(current, (lifted[0], helper))
            current = helper
            lifted = lifted[1:]
        add_rule(current, tuple(lifted))

    # The productions T_a -> a for every lifted terminal.
    for terminal, helper in terminal_helper.items():
        add_rule(helper, (terminal,))

    cnf_grammar = Grammar(
        start=grammar.start,
        variables=set(grammar.variables) | helpers,
        terminals=set(grammar.terminals),
        rules=new_rules,
    )
    return CNFConversion(original=grammar, grammar=cnf_grammar, helpers=helpers)


def is_extended_cnf(grammar: Grammar) -> bool:
    """Return True if every production has one of the four allowed forms."""
    for _, right_side in grammar.productions():
        if len(right_side) > 2:
            return False
        if len(right_side) == 2 and not all(s in grammar.variables for s in right_side):
            return False
    return True
