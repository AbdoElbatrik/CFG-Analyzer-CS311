# ------------------------------------------------------------
# Example cases demonstrating the pre* framework.
#
# Each case gives: a grammar, the application, the input (a word or
# a user automaton), and the EXPECTED answer worked out by hand.
# The ACTUAL answer is computed by run_examples.py (or the
# "Examples" tab of the app) — nothing here is a stored output.
# ------------------------------------------------------------

from __future__ import annotations

from cfg_analyzer.applications import (
    analyze_finiteness,
    derives_into_language,
    is_member,
    nullable_variables,
    productive_variables,
    reachable_variables,
    useful_variables,
)
from cfg_analyzer.automaton import (
    automaton_to_text,
    context_automaton,
    epsilon_automaton,
    parse_automaton,
    pumping_automaton,
    universal_automaton,
    word_automaton,
)
from cfg_analyzer.grammar import parse_grammar, tokenize_word
from cfg_analyzer.parsing import parse_with_pre_star

EXAMPLE_CASES: list[dict] = [
    {
        "title": "Paper Figure 1 — saturation of a(ba)*b",
        "application": "saturation",
        "grammar": "A -> a | B B\nB -> A B | b",
        "automaton": "states: q0 q1 q2\nstart: q0\nfinal: q2\nq0 a q1\nq1 b q2\nq2 a q1",
        "input": "Is A ∈ pre*(L)?  (A is the first variable, so it is the start symbol)",
        "expected": True,
        "explanation": "B ⇒ AB ⇒ ab, so A ⇒ BB ⇒* abab ∈ a(ba)*b; Figure 1 adds (q0, A, q2).",
    },
    {
        "title": "Membership: aabb in {aⁿbⁿ}",
        "application": "membership",
        "grammar": "S -> a S b | ε",
        "input": "aabb",
        "expected": True,
        "explanation": "S ⇒ aSb ⇒ aaSbb ⇒ aabb, so (q0, S, q4) must be added.",
    },
    {
        "title": "Membership: aab is not in {aⁿbⁿ}",
        "application": "membership",
        "grammar": "S -> a S b | ε",
        "input": "aab",
        "expected": False,
        "explanation": "Unequal numbers of a's and b's.",
    },
    {
        "title": "Membership with an ambiguous grammar",
        "application": "membership",
        "grammar": "S -> S S | a",
        "input": "aaaa",
        "expected": True,
        "explanation": "Several parse trees exist; one is enough.",
    },
    {
        "title": "Parsing an arithmetic expression",
        "application": "parse",
        "grammar": "E -> E plus T | T\nT -> T times F | F\nF -> lp E rp | id",
        "input": "id plus id times id",
        "expected": True,
        "explanation": "A leftmost derivation is rebuilt from the saturation reasons.",
    },
    {
        "title": "Nullable variables: pre*({ε})",
        "application": "nullable",
        "grammar": "S -> A B | a\nA -> ε | a A\nB -> A | b",
        "expected": {"S", "A", "B"},
        "explanation": "A -> ε, B -> A, S -> A B.",
    },
    {
        "title": "Productive variables and emptiness: pre*(T*)",
        "application": "productive",
        "grammar": "S -> A | B\nA -> a A\nB -> b",
        "expected": {"S", "B"},
        "explanation": "A -> a A never terminates, so A is unproductive.",
    },
    {
        "title": "Empty language",
        "application": "productive",
        "grammar": "S -> a S | A\nA -> A b",
        "expected": set(),
        "explanation": "No variable can finish; S ∉ pre*(T*), so L(G) = ∅.",
    },
    {
        "title": "Reachable variables: S ∈ pre*(Σ* A Σ*)",
        "application": "reachable",
        "grammar": "S -> a A\nA -> b\nB -> A",
        "expected": {"S", "A"},
        "explanation": "B never appears in a sentential form derived from S.",
    },
    {
        "title": "Useful variables: pre*(T* A T*) ∩ pre*(T*)",
        "application": "useful",
        "grammar": "S -> A B | a\nA -> a\nB -> B b",
        "expected": {"S"},
        "explanation": "B is unproductive, so A (always next to B) is useless too.",
    },
    {
        "title": "Finiteness: a finite language",
        "application": "finiteness",
        "grammar": "S -> a A | b A\nA -> a | b",
        "expected": "finite",
        "explanation": "L = {aa, ab, ba, bb}.",
    },
    {
        "title": "Finiteness: an infinite language",
        "application": "finiteness",
        "grammar": "S -> a S b | ε",
        "expected": "infinite",
        "explanation": "S ⇒ a S b with uv = ab ≠ ε.",
    },
    {
        "title": "Intersection with a regular language: S ∈ pre*(b a*)?",
        "application": "saturation",
        "grammar": "S -> a S b | ε",
        "automaton": "states: p r\nstart: p\nfinal: r\np b r\nr a r",
        "input": "Is S ∈ pre*(L)?  i.e. does some word of b a* belong to {aⁿbⁿ}?",
        "expected": False,
        "explanation": "Every non-empty word of {aⁿbⁿ} starts with a.",
    },
]


def run_case(case: dict) -> dict:
    """
    Run one example through the real implementation.
    Returns the automaton used (as text), the actual answer and some details.
    """
    grammar = parse_grammar(case["grammar"])
    application = case["application"]
    details = ""

    if application == "saturation":
        automaton = parse_automaton(case["automaton"])
        actual, result = derives_into_language(grammar, automaton)
        details = f"{len(result.added)} transitions added, {len(result.steps)} worklist steps"
    elif application == "membership":
        tokens = tokenize_word(grammar, case["input"])
        automaton = word_automaton(tokens)
        actual, result = is_member(grammar, tokens)
        details = f"looked for ({automaton.start}, {grammar.start}, {automaton.states[-1]})"
    elif application == "parse":
        tokens = tokenize_word(grammar, case["input"])
        automaton = word_automaton(tokens)
        parsed = parse_with_pre_star(grammar, tokens)
        actual = parsed.accepted
        details = "\n".join("  ⇒ " + " ".join(form) for form in parsed.derivation)
    elif application == "nullable":
        automaton = epsilon_automaton()
        actual = nullable_variables(grammar)
    elif application == "productive":
        automaton = universal_automaton(sorted(grammar.terminals))
        actual = productive_variables(grammar)
        details = "language is EMPTY" if grammar.start not in actual else "language is non-empty"
    elif application == "reachable":
        automaton = context_automaton(sorted(grammar.symbols()), "A")
        actual = reachable_variables(grammar)
        details = "one Σ*XΣ* automaton per variable X; shown above for X = A"
    elif application == "useful":
        automaton = context_automaton(sorted(grammar.terminals), "A")
        actual = useful_variables(grammar)
        details = "one T*XT* automaton per variable X (shown for X = A), plus pre*(T*)"
    elif application == "finiteness":
        automaton = pumping_automaton(sorted(grammar.terminals), grammar.start)
        outcome = analyze_finiteness(grammar)
        actual = "finite" if outcome.finite else "infinite"
        if outcome.witness_derivation:
            details = "witness: " + " ⇒ ".join(" ".join(f) for f in outcome.witness_derivation)
        details += ("\n  " if details else "") + "one T+XT* ∪ T*XT+ automaton per useful X (shown for X = start)"
    else:
        raise ValueError(f"unknown application {application!r}")

    return {
        "automaton_text": automaton_to_text(automaton),
        "actual": actual,
        "passed": actual == case["expected"],
        "details": details,
    }


def format_answer(value) -> str:
    """Show sets sorted, booleans as Yes/No."""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, set):
        return "{" + ", ".join(sorted(value)) + "}" if value else "∅"
    return str(value)
