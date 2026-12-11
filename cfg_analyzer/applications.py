# ------------------------------------------------------------
# Applications of pre* (Section 5 of the paper)
#
# Every question below is answered by choosing a suitable regular
# language L, building a small automaton for it, running the
# saturation algorithm, and inspecting the result:
#
#   Problem               Regular language L        Question asked
#   --------------------  ------------------------  ------------------------
#   membership of w       {w}                       S ∈ pre*({w}) ?
#   nullable variables    {ε}                       A ∈ pre*({ε}) ?
#   productive variables  T*                        A ∈ pre*(T*) ?
#   emptiness             T*                        S ∉ pre*(T*) ?
#   reachable variables   Σ* A Σ*   (one per A)     S ∈ pre*(Σ*AΣ*) ?
#   useful variables      T* A T*   (one per A)     S ∈ pre*(T*AT*) and A productive
#   finiteness            T+AT* ∪ T*AT+ (per A)     A ∈ pre*(...) in the reduced grammar
#
# Where an application needs an extra step beyond saturation, that
# step is written as a separate, clearly named function here
# (e.g. reduce_grammar() for finiteness).
# ------------------------------------------------------------

from __future__ import annotations

from dataclasses import dataclass

from cfg_analyzer.automaton import (
    Automaton,
    context_automaton,
    epsilon_automaton,
    pumping_automaton,
    universal_automaton,
    word_automaton,
)
from cfg_analyzer.grammar import Grammar
from cfg_analyzer.parsing import leftmost_derivation, remove_helpers, tree_from_transition
from cfg_analyzer.saturation import SaturationResult, pre_star


def _variables_with_loop(result: SaturationResult, variables: set[str]) -> set[str]:
    """
    For a ONE-state automaton with state q: the original variables A such that
    (q, A, q) is in A_pre*, i.e. the one-symbol string A is in pre*(L).
    """
    return {variable for variable in variables if result.derives(variable)}


# ------------------------------------------------------------
# Membership
# ------------------------------------------------------------

def is_member(grammar: Grammar, tokens: list[str]) -> tuple[bool, SaturationResult]:
    """
    w ∈ L(G)  iff  S ⇒* w  iff  S ∈ pre*({w}).

    The automaton for {w} has n + 1 states; we check for the transition
    (q0, S, qn) in the saturated automaton.
    """
    result = pre_star(grammar, word_automaton(tokens))
    return result.derives(grammar.start), result


def derives_into_language(grammar: Grammar, automaton: Automaton) -> tuple[bool, SaturationResult]:
    """
    General question for a user-supplied automaton: is S ∈ pre*(L(A))?
    i.e. can S derive some string of L(A)? If L(A) contains only terminal
    strings, this is exactly "L(G) ∩ L(A) ≠ ∅".
    """
    result = pre_star(grammar, automaton)
    return result.derives(grammar.start), result


# ------------------------------------------------------------
# Nullable, productive, emptiness
# ------------------------------------------------------------

def nullable_variables(grammar: Grammar) -> set[str]:
    """A is nullable  iff  A ⇒* ε  iff  A ∈ pre*({ε}).  One saturation gives all of them."""
    result = pre_star(grammar, epsilon_automaton())
    return _variables_with_loop(result, grammar.variables)


def productive_variables(grammar: Grammar) -> set[str]:
    """
    A is productive  iff  A ⇒* w for some w ∈ T*  iff  A ∈ pre*(T*).
    T* needs a single state, so one saturation gives all productive variables.
    """
    result = pre_star(grammar, universal_automaton(grammar.terminals))
    return _variables_with_loop(result, grammar.variables)


def is_empty(grammar: Grammar) -> bool:
    """L(G) = ∅  iff  S is not productive  iff  S ∉ pre*(T*)."""
    return grammar.start not in productive_variables(grammar)


# ------------------------------------------------------------
# Reachable and useful variables (one saturation PER variable)
# ------------------------------------------------------------

def reachable_variables(grammar: Grammar) -> set[str]:
    """
    Textbook reachability: S ⇒* α A β for some α, β ∈ Σ*.
    Equivalent to S ∈ pre*(Σ* A Σ*). The paper's two-state automaton is used
    with loops over all of Σ = V ∪ T. Needs one saturation per variable.
    """
    alphabet = grammar.symbols()
    return {
        variable
        for variable in grammar.variables
        if pre_star(grammar, context_automaton(alphabet, variable)).derives(grammar.start)
    }


def reachable_with_terminal_context(grammar: Grammar) -> set[str]:
    """
    The paper's test: S ⇒* w1 A w2 with w1, w2 ∈ T*, i.e. S ∈ pre*(T* A T*).
    Stronger than textbook reachability: the symbols around A must be
    able to turn into terminals. One saturation per variable.
    """
    return {
        variable
        for variable in grammar.variables
        if pre_star(grammar, context_automaton(grammar.terminals, variable)).derives(grammar.start)
    }


def useful_variables(grammar: Grammar) -> set[str]:
    """
    A is useful iff S ⇒* w1 A w2 ⇒* w for terminal strings w1, w2, w,
    iff  S ∈ pre*(T*AT*)  and  A ∈ pre*(T*)   (Section 5).
    """
    return reachable_with_terminal_context(grammar) & productive_variables(grammar)


def reduce_grammar(grammar: Grammar, useful: set[str]) -> Grammar | None:
    """
    EXTRA STEP (not a pre* computation): delete every production that
    mentions a useless variable. Returns None if the start symbol is useless
    (then L(G) = ∅ and there is nothing left).
    """
    if grammar.start not in useful:
        return None
    rules = {
        left_side: [
            rhs for rhs in alternatives
            if all(symbol in useful or symbol not in grammar.variables for symbol in rhs)
        ]
        for left_side, alternatives in grammar.rules.items()
        if left_side in useful
    }
    terminals = {
        symbol
        for alternatives in rules.values()
        for rhs in alternatives
        for symbol in rhs
        if symbol not in grammar.variables
    }
    return Grammar(start=grammar.start, variables=set(useful), terminals=terminals, rules=rules)


# ------------------------------------------------------------
# Finiteness
# ------------------------------------------------------------

@dataclass
class FinitenessResult:
    """Outcome of the finiteness test."""

    finite: bool
    empty: bool
    useful: set[str]
    reduced: Grammar | None
    pumpable: dict[str, bool]                 # A -> does A ⇒* uAv with uv ≠ ε ?
    witness_variable: str | None = None
    witness_derivation: list[list[str]] | None = None   # A ⇒ ... ⇒ u A v


def analyze_finiteness(grammar: Grammar) -> FinitenessResult:
    """
    Section 5: first remove useless symbols, then L(G) is infinite iff some
    variable A satisfies A ⇒* uAv with u, v ∈ T* and uv ≠ ε, i.e.
    A ∈ pre*(T+AT* ∪ T*AT+) for some A of the reduced grammar.

    For the first such A we also extract a witness derivation A ⇒* uAv from
    the saturation reasons (the same mechanism used for parsing).
    """
    useful = useful_variables(grammar)
    reduced = reduce_grammar(grammar, useful)
    if reduced is None:
        return FinitenessResult(True, True, useful, None, {})

    pumpable: dict[str, bool] = {}
    witness_variable = None
    witness_derivation = None

    for variable in sorted(reduced.variables):
        automaton = pumping_automaton(reduced.terminals, variable)
        result = pre_star(reduced, automaton)
        pumpable[variable] = result.derives(variable)

        if pumpable[variable] and witness_variable is None:
            witness_variable = variable
            final_state = next(iter(automaton.finals))
            cnf_tree = tree_from_transition(result, (automaton.start, variable, final_state))
            tree = remove_helpers(cnf_tree, result.conversion.helpers)
            witness_derivation = leftmost_derivation(tree)

    return FinitenessResult(
        finite=not any(pumpable.values()),
        empty=False,
        useful=useful,
        reduced=reduced,
        pumpable=pumpable,
        witness_variable=witness_variable,
        witness_derivation=witness_derivation,
    )


# ------------------------------------------------------------
# Everything at once (used by the user interface)
# ------------------------------------------------------------

def analyze_with_pre_star(grammar: Grammar) -> dict:
    """Run every grammar-property test that is based on pre*."""
    productive = productive_variables(grammar)
    context_reachable = reachable_with_terminal_context(grammar)
    return {
        "nullable": nullable_variables(grammar),
        "productive": productive,
        "reachable": reachable_variables(grammar),
        "context_reachable": context_reachable,
        "useful": productive & context_reachable,
        "empty": grammar.start not in productive,
    }
