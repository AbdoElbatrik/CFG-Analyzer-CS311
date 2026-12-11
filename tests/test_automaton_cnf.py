# ------------------------------------------------------------
# Tests for the automaton module and the extended-CNF conversion.
# ------------------------------------------------------------

import pytest

from cfg_analyzer.automaton import (
    Automaton,
    AutomatonError,
    automaton_to_text,
    context_automaton,
    epsilon_automaton,
    parse_automaton,
    pumping_automaton,
    universal_automaton,
    word_automaton,
)
from cfg_analyzer.cnf import is_extended_cnf, to_extended_cnf
from cfg_analyzer.grammar import parse_grammar


# ---------------- automata ----------------

def test_parse_automaton_and_acceptance():
    """Automaton for a(ba)*b from Figure 1 (left) of the paper."""
    automaton = parse_automaton(
        "states: q0 q1 q2\nstart: q0\nfinal: q2\nq0 a q1\nq1 b q2\nq2 a q1"
    )
    assert automaton.accepts(["a", "b"])
    assert automaton.accepts(["a", "b", "a", "b"])
    assert not automaton.accepts(["a"])
    assert not automaton.accepts([])


def test_automaton_text_round_trip():
    """parse_automaton(automaton_to_text(A)) gives back the same automaton."""
    automaton = word_automaton(["a", "b", "c"])
    again = parse_automaton(automaton_to_text(automaton))
    assert again.transitions == automaton.transitions
    assert again.finals == automaton.finals
    assert again.start == automaton.start


@pytest.mark.parametrize("text", [
    "start: q0\nfinal: q0",                         # no states line
    "states: q0\nfinal: q0",                        # no start line
    "states: q0\nstart: q0",                        # no final line
    "states: q0\nstart: q9\nfinal: q0",             # undeclared start
    "states: q0\nstart: q0\nfinal: q0\nq0 a q7",    # undeclared target
    "states: q0\nstart: q0\nfinal: q0\nq0 a",       # malformed transition
])
def test_invalid_automata_are_rejected(text):
    with pytest.raises(AutomatonError):
        parse_automaton(text)


def test_word_automaton_has_n_plus_one_states():
    automaton = word_automaton(["x", "y"])
    assert automaton.states == ["q0", "q1", "q2"]
    assert automaton.accepts(["x", "y"]) and not automaton.accepts(["x"])


def test_builders_accept_the_intended_languages():
    terminals = {"a", "b"}
    assert epsilon_automaton().accepts([]) and not epsilon_automaton().accepts(["a"])

    star = universal_automaton(terminals)
    assert star.accepts([]) and star.accepts(["a", "b", "b"])
    assert not star.accepts(["A"])

    tat = context_automaton(terminals, "A")              # T* A T*
    assert tat.accepts(["A"]) and tat.accepts(["a", "A", "b"])
    assert not tat.accepts(["a", "b"]) and not tat.accepts(["A", "A"])

    pump = pumping_automaton(terminals, "A")             # T+AT* ∪ T*AT+
    assert not pump.accepts(["A"])                       # uv = ε is excluded
    assert pump.accepts(["a", "A"]) and pump.accepts(["A", "b"])
    assert pump.accepts(["a", "A", "b", "b"])
    assert not pump.accepts(["a", "b"])


# ---------------- extended CNF ----------------

def test_cnf_conversion_produces_allowed_forms_only():
    grammar = parse_grammar("S -> a S b c | A\nA -> ε | a")
    conversion = to_extended_cnf(grammar)
    assert not is_extended_cnf(grammar)
    assert is_extended_cnf(conversion.grammar)
    # The four forms of the paper are kept untouched:
    assert ("A",) in conversion.grammar.rules["S"]       # A -> B   (unit)
    assert () in conversion.grammar.rules["A"]            # A -> ε
    assert ("a",) in conversion.grammar.rules["A"]        # A -> a


def test_cnf_conversion_details():
    """S -> a S b becomes S -> T_a S_1, S_1 -> S T_b, T_a -> a, T_b -> b."""
    conversion = to_extended_cnf(parse_grammar("S -> a S b | ε"))
    rules = conversion.grammar.rules
    assert rules["S"] == [("T_a", "S_1"), ()]
    assert rules["S_1"] == [("S", "T_b")]
    assert rules["T_a"] == [("a",)] and rules["T_b"] == [("b",)]
    assert conversion.helpers == {"T_a", "T_b", "S_1"}
    assert conversion.grammar.start == "S"


def test_cnf_helper_names_never_clash_with_user_names():
    """The user already uses T_a and S_1, so fresh names must differ."""
    conversion = to_extended_cnf(parse_grammar("S -> a b c | T_a S_1\nT_a -> x\nS_1 -> y"))
    assert conversion.helpers.isdisjoint({"T_a", "S_1", "S"})
    assert is_extended_cnf(conversion.grammar)


def test_already_cnf_grammar_is_unchanged():
    grammar = parse_grammar("A -> a | B B\nB -> A B | b")
    conversion = to_extended_cnf(grammar)
    assert conversion.helpers == set()
    assert conversion.grammar.rules == grammar.rules


def test_automaton_requires_declared_states():
    with pytest.raises(AutomatonError):
        Automaton(["q"], "q", {"z"}, set())
