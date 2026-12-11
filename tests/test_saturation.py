# ------------------------------------------------------------
# Tests for the saturation algorithm (Sections 3 and 4 of the paper).
#
# Each test states its input grammar, its input automaton, and the
# expected result; assertion messages print the actual result.
# ------------------------------------------------------------

import itertools
import random

import pytest

from cfg_analyzer.automaton import Automaton, parse_automaton, word_automaton
from cfg_analyzer.cnf import to_extended_cnf
from cfg_analyzer.grammar import parse_grammar
from cfg_analyzer.saturation import pre_star, saturate, saturate_by_rule

# Figure 1 of the paper.
FIGURE1_GRAMMAR = "A -> a | B B\nB -> A B | b"
FIGURE1_AUTOMATON = "states: q0 q1 q2\nstart: q0\nfinal: q2\nq0 a q1\nq1 b q2\nq2 a q1"


def figure1():
    return pre_star(parse_grammar(FIGURE1_GRAMMAR), parse_automaton(FIGURE1_AUTOMATON))


# ---------------- the paper's worked example ----------------

def test_figure1_added_transitions_match_the_paper():
    """
    Grammar   A -> a | BB,  B -> AB | b
    Automaton q0 -a-> q1 -b-> q2 -a-> q1, final q2   (Figure 1, left)
    Expected  exactly the eight transitions listed in Section 3 (Figure 1, right).
    """
    expected = {
        ("q0", "A", "q1"), ("q1", "B", "q2"), ("q2", "A", "q1"),   # from A -> a, B -> b
        ("q0", "B", "q2"), ("q2", "B", "q2"),                      # from B -> AB
        ("q0", "A", "q2"), ("q1", "A", "q2"), ("q2", "A", "q2"),   # from A -> BB
    }
    actual = figure1().added
    assert actual == expected, f"expected {sorted(expected)}, got {sorted(actual)}"


def test_no_new_states_and_only_variable_labels_added():
    result = figure1()
    assert result.saturated.states == result.original.states
    assert all(symbol in {"A", "B"} for _, symbol, _ in result.added)


def test_initial_worklist_lines_1_to_3():
    """η after lines 1–3 = δ followed by the transitions from A -> a and B -> b."""
    result = figure1()
    assert result.initial_queue == [
        ("q0", "a", "q1"), ("q1", "b", "q2"), ("q2", "a", "q1"),   # line 1: η ← δ
        ("q0", "A", "q1"), ("q1", "B", "q2"), ("q2", "A", "q1"),   # line 2
    ]


# ---------------- each production form ----------------

def test_terminal_rule_line_2():
    """Grammar S -> a, automaton for {a}: expect (q0, S, q1) from line 2."""
    result = pre_star(parse_grammar("S -> a"), word_automaton(["a"]))
    assert result.added == {("q0", "S", "q1")}
    assert result.reasons[("q0", "S", "q1")].paper_line == 2


def test_epsilon_rule_line_3():
    """Grammar S -> ε, two-state automaton: expect a loop (q, S, q) on EVERY state."""
    result = pre_star(parse_grammar("S -> ε"), word_automaton(["a"]))
    assert result.added == {("q0", "S", "q0"), ("q1", "S", "q1")}
    assert {result.reasons[t].paper_line for t in result.added} == {3}


def test_unit_rule_line_9():
    """Grammar S -> A, A -> a, automaton for {a}: (q0, S, q1) is justified by line 9."""
    result = pre_star(parse_grammar("S -> A\nA -> a"), word_automaton(["a"]))
    reason = result.reasons[("q0", "S", "q1")]
    assert reason.kind == "unit" and reason.paper_line == 9
    assert reason.premises == (("q0", "A", "q1"),)


def test_binary_rule_line_15_when_left_part_is_processed_first():
    """S -> A B with δ = {(q0,A,q1), (q1,B,q2)}: (q0,A,q1) is examined first,
    so the combination is found when (q1,B,q2) is examined — line 15."""
    grammar = parse_grammar("S -> A B\nA -> A\nB -> B")
    automaton = Automaton(["q0", "q1", "q2"], "q0", {"q2"},
                          {("q0", "A", "q1"), ("q1", "B", "q2")})
    result = saturate(to_extended_cnf(grammar).grammar, automaton)
    assert result.reasons[("q0", "S", "q2")].paper_line == 15


def test_binary_rule_line_12_when_right_part_is_processed_first():
    """Same input but q1 declared first, so (q1,B,q2) is examined first and the
    combination is found when (q0,A,q1) is examined — line 12. Same final result."""
    grammar = parse_grammar("S -> A B\nA -> A\nB -> B")
    automaton = Automaton(["q1", "q0", "q2"], "q0", {"q2"},
                          {("q0", "A", "q1"), ("q1", "B", "q2")})
    result = saturate(to_extended_cnf(grammar).grammar, automaton)
    assert result.reasons[("q0", "S", "q2")].paper_line == 12
    assert ("q0", "S", "q2") in result.saturated.transitions


def test_saturate_rejects_non_cnf_grammar():
    with pytest.raises(ValueError):
        saturate(parse_grammar("S -> a S b"), word_automaton(["a"]))


# ---------------- worklist, duplicates, fixed point ----------------

def test_each_transition_examined_exactly_once():
    """Every transition of δ' appears in exactly one step; the duplicate check fires."""
    result = figure1()
    examined = [step.transition for step in result.steps]
    assert len(examined) == len(set(examined))
    assert set(examined) == result.saturated.transitions
    assert result.stats["worklist_pops"] == len(examined)
    assert result.stats["duplicates_avoided"] > 0   # Figure 1 has re-derivable transitions


def test_result_is_a_fixed_point():
    """Applying the saturation rule again to A_pre* must not add anything."""
    grammar = parse_grammar(FIGURE1_GRAMMAR)
    result = pre_star(grammar, parse_automaton(FIGURE1_AUTOMATON))
    assert saturate_by_rule(grammar, result.saturated) == result.saturated.transitions


@pytest.mark.parametrize("grammar_text, word, expected", [
    ("S -> A\nA -> S | a", "a", True),        # unit cycle; language {a}
    ("S -> A\nA -> S | a", "aaa", False),
    ("S -> S S | ε", "", True),               # ε and binary recursion; language {ε}
    ("S -> S S | ε", "aaa", False),
    ("S -> S | S S | a", "aaa", True),        # self-unit loop; language a+
])
def test_terminates_on_cyclic_grammars(grammar_text, word, expected):
    """Cycles in the grammar must not make the worklist run forever."""
    result = pre_star(parse_grammar(grammar_text), word_automaton(list(word)))
    assert result.derives("S") == expected


def test_original_language_is_kept():
    """L ⊆ pre*(L): every word accepted before saturation is still accepted."""
    result = figure1()
    for word in (["a", "b"], ["a", "b", "a", "b"]):
        assert result.saturated.accepts(word)


def test_predecessors_are_recognised():
    """
    Figure 1: L = a(ba)*b. A ⇒ a and B ⇒ b, so 'A b', 'a B', 'A B' are predecessors
    of 'ab'; the one-symbol string 'B' is a predecessor too (B ⇒ AB ⇒ aB ⇒ ab).
    'b' alone is not a predecessor of anything in L.
    """
    automaton = figure1().saturated
    for sentential_form in (["A", "b"], ["a", "B"], ["A", "B"], ["B"], ["A"]):
        assert automaton.accepts(sentential_form), sentential_form
    assert not automaton.accepts(["b"])


# ---------------- Section 4 algorithm = Section 3 procedure ----------------

GRAMMARS = [
    "S -> a S b | ε",
    "S -> S S | a",
    "S -> a S | b S | ε",
    "E -> E plus T | T\nT -> T times F | F\nF -> lp E rp | id",
    "S -> A B C\nA -> a | ε\nB -> b B | ε\nC -> c",
    "S -> A\nA -> B\nB -> S | a b",
    FIGURE1_GRAMMAR,
]


def random_automaton(symbols, rng, states=3, transitions=6):
    """A small random automaton over the given symbols (seeded, so reproducible)."""
    names = [f"q{i}" for i in range(states)]
    delta = {(rng.choice(names), rng.choice(symbols), rng.choice(names))
             for _ in range(transitions)}
    finals = {name for name in names if rng.random() < 0.4} or {names[-1]}
    return Automaton(names, names[0], finals, delta)


@pytest.mark.parametrize("grammar_text", GRAMMARS)
def test_worklist_algorithm_equals_direct_saturation_rule(grammar_text):
    """
    For random automata over Σ = V ∪ T, the Section 4 algorithm (on the
    extended-CNF grammar) and the Section 3 rule (on the original grammar)
    must agree on every transition labelled by an original symbol.
    """
    grammar = parse_grammar(grammar_text)
    symbols = sorted(grammar.symbols())
    rng = random.Random(311)
    for _ in range(25):
        automaton = random_automaton(symbols, rng)
        fast = pre_star(grammar, automaton).saturated.transitions
        fast_original = {t for t in fast if t[1] in symbols}
        reference = saturate_by_rule(grammar, automaton)
        assert fast_original == reference, f"automaton {sorted(automaton.transitions)}"


@pytest.mark.parametrize("grammar_text", GRAMMARS)
def test_result_is_independent_of_input_order(grammar_text):
    """Declaring the states in a different order changes the trace, not the result."""
    grammar = parse_grammar(grammar_text)
    tokens = sorted(grammar.terminals)[:2] * 2
    base = word_automaton(tokens)
    results = set()
    for order in itertools.permutations(base.states):
        automaton = Automaton(list(order), base.start, set(base.finals), set(base.transitions))
        results.add(frozenset(pre_star(grammar, automaton).saturated.transitions))
    assert len(results) == 1
