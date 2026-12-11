# ------------------------------------------------------------
# Tests for the applications of pre* (Section 5 of the paper):
# membership, parsing, nullable / productive / reachable / useful
# variables, emptiness, finiteness, and other target automata.
#
# Results are cross-checked against INDEPENDENT algorithms already in
# the project: the Earley recognizer and the classical fixed-point
# analysis. Agreement between different algorithms is strong evidence
# that the pre* implementation is correct.
# ------------------------------------------------------------

import itertools
from dataclasses import replace

import pytest

from cfg_analyzer.analysis import analyze_grammar
from cfg_analyzer.applications import (
    analyze_finiteness,
    analyze_with_pre_star,
    derives_into_language,
    is_empty,
    is_member,
    nullable_variables,
    productive_variables,
    reachable_variables,
    reachable_with_terminal_context,
    reduce_grammar,
    useful_variables,
)
from cfg_analyzer.automaton import parse_automaton
from cfg_analyzer.earley import earley_membership
from cfg_analyzer.grammar import parse_grammar
from cfg_analyzer.parsing import parse_with_pre_star

GRAMMARS = {
    "balanced":     "S -> a S b | ε",
    "one_or_more":  "S -> a S | a",
    "all_ab":       "S -> a S | b S | ε",
    "ambiguous":    "S -> S S | a | b",
    "palindromes":  "S -> a S a | b S b | a | b | ε",
    "equal_ab":     "S -> a S b S | b S a S | ε",
    "finite":       "S -> a A | b A\nA -> a | b",
    "units_eps":    "S -> A B\nA -> a A | ε\nB -> C\nC -> b | ε",
    "figure1":      "A -> a | B B\nB -> A B | b",
}


def words_up_to(alphabet, length):
    """All strings over `alphabet` of length 0 .. length."""
    for n in range(length + 1):
        yield from (list(w) for w in itertools.product(sorted(alphabet), repeat=n))


# ---------------- membership ----------------

@pytest.mark.parametrize("name, word, expected", [
    ("balanced", "", True), ("balanced", "ab", True), ("balanced", "aaabbb", True),
    ("balanced", "aab", False), ("balanced", "ba", False),
    ("one_or_more", "", False), ("one_or_more", "aaaa", True),
    ("ambiguous", "abab", True), ("ambiguous", "", False),
    ("palindromes", "abba", True), ("palindromes", "abab", False),
    ("finite", "ab", True), ("finite", "aab", False),
    ("units_eps", "", True), ("units_eps", "aab", True), ("units_eps", "ba", False),
])
def test_membership_known_cases(name, word, expected):
    accepted, _ = is_member(parse_grammar(GRAMMARS[name]), list(word))
    assert accepted == expected, f"grammar {name!r}, word {word!r}: got {accepted}"


@pytest.mark.parametrize("name", list(GRAMMARS))
def test_membership_agrees_with_earley_on_all_short_words(name):
    """pre*-membership and Earley must agree on every word up to length 6."""
    grammar = parse_grammar(GRAMMARS[name])
    for word in words_up_to(grammar.terminals, 6):
        assert is_member(grammar, word)[0] == earley_membership(grammar, word)[0], word


def test_membership_with_multi_character_tokens():
    grammar = parse_grammar("E -> E plus T | T\nT -> T times F | F\nF -> lp E rp | id")
    assert is_member(grammar, "id plus id times id".split())[0]
    assert is_member(grammar, "lp id plus id rp times id".split())[0]
    assert not is_member(grammar, "id plus".split())[0]


def test_word_automaton_transitions_mean_substring_derivations():
    """
    Section 5: in pre*({w}), (q_i, A, q_j) holds iff A ⇒* w_{i+1} ... w_j.
    (This is exactly the information in a CYK table.) Checked with Earley.
    """
    grammar = parse_grammar(GRAMMARS["figure1"])
    word = list("abab")
    _, result = is_member(grammar, word)
    for variable in grammar.variables:
        for i in range(len(word) + 1):
            for j in range(i, len(word) + 1):
                has_transition = (f"q{i}", variable, f"q{j}") in result.saturated.transitions
                earley = earley_membership(replace(grammar, start=variable), word[i:j])[0]
                assert has_transition == earley, (variable, i, j)


# ---------------- parsing ----------------

def assert_valid_leftmost_derivation(grammar, derivation, word):
    """Each step must rewrite the LEFTMOST variable with a production of the grammar."""
    assert derivation[0] == [grammar.start]
    assert derivation[-1] == word
    for before, after in zip(derivation, derivation[1:]):
        index = next(i for i, s in enumerate(before) if s in grammar.variables)
        prefix, variable, suffix = before[:index], before[index], before[index + 1:]
        assert after[:index] == prefix
        body_length = len(after) - len(before) + 1
        body = tuple(after[index:index + body_length])
        assert after[index + body_length:] == suffix
        assert body in grammar.rules[variable], f"{variable} -> {body} is not a production"


@pytest.mark.parametrize("name, word", [
    ("balanced", "aabb"), ("balanced", ""), ("ambiguous", "abab"),
    ("palindromes", "abbba"), ("equal_ab", "abba"), ("units_eps", "aab"),
    ("figure1", "abab"),
])
def test_parse_produces_a_valid_derivation(name, word):
    grammar = parse_grammar(GRAMMARS[name])
    result = parse_with_pre_star(grammar, list(word))
    assert result.accepted
    assert result.tree.yield_symbols() == list(word)
    assert_valid_leftmost_derivation(grammar, result.derivation, list(word))


def test_parse_tree_uses_original_grammar_not_helpers():
    """S -> a S b is binarised internally, but the tree must show S -> a S b."""
    grammar = parse_grammar("S -> a S b | ε")
    tree = parse_with_pre_star(grammar, list("ab")).tree
    assert [child.symbol for child in tree.children] == ["a", "S", "b"]


def test_parse_rejected_word_has_no_tree():
    result = parse_with_pre_star(parse_grammar("S -> a S b | ε"), list("abb"))
    assert not result.accepted and result.tree is None and result.derivation == []


# ---------------- nullable, productive, reachable, emptiness ----------------

PROPERTY_GRAMMARS = list(GRAMMARS.values()) + [
    "S -> A\nA -> ε",
    "S -> A\nA -> a\nB -> b",
    "S -> A\nA -> A",
    "S -> A B\nA -> a\nB -> B",
    "S -> A | B\nA -> A a\nB -> b\nC -> C c | D\nD -> ε",
]


@pytest.mark.parametrize("grammar_text", PROPERTY_GRAMMARS)
def test_properties_agree_with_classical_algorithms(grammar_text):
    """The pre*-based answers must equal the classical fixed-point answers."""
    grammar = parse_grammar(grammar_text)
    classical = analyze_grammar(grammar)
    framework = analyze_with_pre_star(grammar)
    for key in ("nullable", "productive", "reachable", "empty"):
        assert framework[key] == classical[key], f"{key}: {framework[key]} vs {classical[key]}"


def test_nullable_through_a_chain():
    """S -> A B, A -> ε, B -> A: all three variables are nullable."""
    assert nullable_variables(parse_grammar("S -> A B\nA -> ε\nB -> A")) == {"S", "A", "B"}


def test_empty_language():
    assert is_empty(parse_grammar("S -> A\nA -> A"))
    assert is_empty(parse_grammar("S -> a S"))
    assert not is_empty(parse_grammar("S -> a S | b"))


def test_productive_without_terminals():
    """With no terminals T* = {ε}; only nullable variables are productive."""
    assert productive_variables(parse_grammar("S -> A | S\nA -> ε")) == {"S", "A"}


def test_terminal_context_reachability_differs_from_textbook_reachability():
    """
    S -> A B, A -> a, B -> B.  Textbook: A and B are reachable.
    Paper's T*AT* test: A is NOT (its neighbour B never becomes terminal),
    but B is (S ⇒ A B ⇒ a B). Useful = productive ∩ T*AT*-reachable = ∅.
    """
    grammar = parse_grammar("S -> A B\nA -> a\nB -> B")
    assert reachable_variables(grammar) == {"S", "A", "B"}
    assert reachable_with_terminal_context(grammar) == {"S", "B"}
    assert useful_variables(grammar) == set()


def test_useful_variables_and_reduction():
    grammar = parse_grammar("S -> A | B\nA -> A a\nB -> b\nC -> c")
    assert useful_variables(grammar) == {"S", "B"}
    reduced = reduce_grammar(grammar, {"S", "B"})
    assert reduced.rules == {"S": [("B",)], "B": [("b",)]}


# ---------------- finiteness ----------------

@pytest.mark.parametrize("grammar_text, finite", [
    ("S -> a A | b A\nA -> a | b", True),          # {aa, ab, ba, bb}
    ("S -> a | b", True),
    ("S -> ε", True),
    ("S -> A\nA -> A B | a\nB -> ε", True),        # A ⇒ AB ⇒ A, but uv = ε
    ("S -> A | a\nA -> A", True),                  # useless recursion is ignored
    ("S -> a S | B\nB -> B", True),                # language is empty
    ("S -> a S b | ε", False),
    ("S -> S S | a", False),
    ("S -> A B\nA -> a A | a\nB -> b", False),
    ("S -> A\nA -> B\nB -> b A | c", False),       # recursion through a chain
])
def test_finiteness(grammar_text, finite):
    result = analyze_finiteness(parse_grammar(grammar_text))
    assert result.finite == finite, f"{grammar_text!r}: pumpable = {result.pumpable}"


def test_finiteness_witness_is_a_real_pump():
    """For an infinite language the witness must be a derivation A ⇒* uAv, uv ≠ ε."""
    grammar = parse_grammar("S -> A B\nA -> a A | a\nB -> b")
    result = analyze_finiteness(grammar)
    final_form = result.witness_derivation[-1]
    variable = result.witness_variable
    assert result.witness_derivation[0] == [variable]
    assert final_form.count(variable) == 1 and len(final_form) > 1
    assert all(s in grammar.terminals for s in final_form if s != variable)


def test_finiteness_agrees_with_counting_words():
    """For a finite grammar, no word longer than the longest one exists (sanity check)."""
    grammar = parse_grammar("S -> A A\nA -> a | b | ε")
    assert analyze_finiteness(grammar).finite
    long_words = [w for w in words_up_to(grammar.terminals, 4)
                  if len(w) > 2 and earley_membership(grammar, w)[0]]
    assert long_words == []


# ---------------- other regular target languages ----------------

@pytest.mark.parametrize("automaton_text, expected", [
    # a b*  — contains "ab" ∈ { aⁿbⁿ }
    ("states: p r\nstart: p\nfinal: r\np a r\nr b r", True),
    # b a*  — no word of { aⁿbⁿ } starts with b, and ε ∉ b a*
    ("states: p r\nstart: p\nfinal: r\np b r\nr a r", False),
    # words of odd length — aⁿbⁿ always has even length
    ("states: e o\nstart: e\nfinal: o\ne a o\ne b o\no a e\no b e", False),
    # the single sentential form  a S b  — S ⇒ a S b in one step
    ("states: x y z w\nstart: x\nfinal: w\nx a y\ny S z\nz b w", True),
])
def test_derives_into_arbitrary_regular_language(automaton_text, expected):
    """Grammar S -> a S b | ε against several target automata: is S ∈ pre*(L)?"""
    grammar = parse_grammar("S -> a S b | ε")
    actual, _ = derives_into_language(grammar, parse_automaton(automaton_text))
    assert actual == expected
