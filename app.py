# ------------------------------------------------------------
# CFG Analyzer & Membership Tester
# Main Streamlit user interface.
#
# The interface is organised in tabs that follow the paper:
#   grammar → automaton → saturation (pre*) → applications.
# All results shown are computed live by the cfg_analyzer package.
# ------------------------------------------------------------

import streamlit as st

from cfg_analyzer.analysis import analyze_grammar
from cfg_analyzer.applications import analyze_finiteness, analyze_with_pre_star
from cfg_analyzer.automaton import (
    Automaton,
    AutomatonError,
    automaton_to_dot,
    automaton_to_text,
    context_automaton,
    epsilon_automaton,
    parse_automaton,
    pumping_automaton,
    universal_automaton,
    word_automaton,
)
from cfg_analyzer.cnf import to_extended_cnf
from cfg_analyzer.earley import earley_membership
from cfg_analyzer.grammar import (
    GrammarError,
    grammar_to_text,
    parse_grammar,
    tokenize_word,
)
from cfg_analyzer.parsing import parse_with_pre_star, tree_to_dot, tree_to_text
from cfg_analyzer.saturation import format_transition, pre_star
from examples.example_cases import EXAMPLE_CASES, format_answer, run_case

st.set_page_config(page_title="CFG Analyzer", page_icon="🧩", layout="wide")

st.title("🧩 CFG Analyzer & Membership Tester")
st.caption(
    "Implementation of the automaton-saturation (pre*) framework from "
    "J. Esparza, P. Rossmanith, S. Schwoon — “A Uniform Framework for Problems on "
    "Context-Free Grammars” (arXiv:2410.19386)."
)


# ------------------------------------------------------------
# Preset grammars. Some presets also come with a target automaton.
# ------------------------------------------------------------

FIGURE1_AUTOMATON = "states: q0 q1 q2\nstart: q0\nfinal: q2\nq0 a q1\nq1 b q2\nq2 a q1"

EXAMPLES = {
    "Balanced a's and b's": {
        "grammar": "S -> a S b | ε",
        "description": "Generates ε, ab, aabb, aaabbb, and so on.",
    },
    "Paper Figure 1 grammar": {
        "grammar": "A -> a | B B\nB -> A B | b",
        "description": "The worked example of Section 3 (also loads the Figure 1 automaton).",
        "automaton": FIGURE1_AUTOMATON,
    },
    "One or more a's": {
        "grammar": "S -> a S | a",
        "description": "Generates a, aa, aaa, aaaa, and so on.",
    },
    "Strings over a and b": {
        "grammar": "S -> a S | b S | ε",
        "description": "Generates every string over the alphabet {a, b}, including ε.",
    },
    "Equal number of a's followed by b's": {
        "grammar": "S -> a S b | a b",
        "description": "Generates ab, aabb, aaabbb, and so on.",
    },
    "Simple choice: a or b": {
        "grammar": "S -> a | b",
        "description": "Generates exactly one terminal: a or b.",
    },
    "Two-symbol strings (finite)": {
        "grammar": "S -> a A | b A\nA -> a | b",
        "description": "Generates aa, ab, ba, and bb — a finite language.",
    },
    "Nullable variable example": {
        "grammar": "S -> A\nA -> a | ε",
        "description": "A can generate either a or the empty string.",
    },
    "Ambiguous grammar": {
        "grammar": "S -> S S | a | b",
        "description": "Every non-empty string over {a, b}; most have several parse trees.",
    },
    "Useless and unproductive variables": {
        "grammar": "S -> A B | a\nA -> a\nB -> B b\nC -> c",
        "description": "B is unproductive, C is unreachable, A only appears next to B.",
    },
    "Empty language": {
        "grammar": "S -> a S | A\nA -> A b",
        "description": "No derivation ever finishes: L(G) = ∅.",
    },
    "Recursive arithmetic-style grammar": {
        "grammar": "Expr -> Expr plus Term | Term\nTerm -> id",
        "description": "A small grammar with two variables and multi-character terminals.",
    },
}

DEFAULT_EXAMPLE = "Balanced a's and b's"

AUTOMATON_PRESETS = [
    "Word automaton {w}  (membership)",
    "T*  (all terminal strings — productivity)",
    "{ε}  (nullable variables)",
    "T* X T*  (reachability with terminal context)",
    "T+ X T* ∪ T* X T+  (finiteness)",
    "Paper Figure 1 automaton  a(ba)*b",
]


# ------------------------------------------------------------
# Session state and callbacks
# ------------------------------------------------------------

st.session_state.setdefault("grammar_input", EXAMPLES[DEFAULT_EXAMPLE]["grammar"])
st.session_state.setdefault("selected_example", DEFAULT_EXAMPLE)
st.session_state.setdefault("automaton_input", automaton_to_text(word_automaton(list("aabb"))))


def load_selected_example() -> None:
    """Copy the selected preset grammar (and automaton, if any) into the editors."""
    preset = EXAMPLES[st.session_state["selected_example"]]
    st.session_state["grammar_input"] = preset["grammar"]
    if "automaton" in preset:
        st.session_state["automaton_input"] = preset["automaton"]


def reset_grammar() -> None:
    """Restore the default grammar and automaton."""
    st.session_state["selected_example"] = DEFAULT_EXAMPLE
    st.session_state["grammar_input"] = EXAMPLES[DEFAULT_EXAMPLE]["grammar"]
    st.session_state["automaton_input"] = automaton_to_text(word_automaton(list("aabb")))


def load_example_case(index: int) -> None:
    """Load an example case from examples/example_cases.py into the editors."""
    case = EXAMPLE_CASES[index]
    st.session_state["grammar_input"] = case["grammar"]
    if "automaton" in case:
        st.session_state["automaton_input"] = case["automaton"]


# ------------------------------------------------------------
# Small display helpers
# ------------------------------------------------------------

def show_set(values: set) -> None:
    """Show a set of symbols as a code line."""
    st.code(", ".join(sorted(values)) if values else "∅ (none)")


def visible(automaton: Automaton, helpers: set, hide_helpers: bool) -> Automaton:
    """Optionally hide transitions labelled by CNF helper variables."""
    if not hide_helpers:
        return automaton
    return automaton.copy_with({t for t in automaton.transitions if t[1] not in helpers})


# ------------------------------------------------------------
# Sidebar
# ------------------------------------------------------------

with st.sidebar:
    st.header("How to use")
    st.markdown(
        """
        1. **Grammar** — enter or load a grammar.
        2. **Automaton** — choose a regular target language L.
        3. **Saturation** — watch the algorithm compute pre*(L).
        4. The other tabs apply pre* to classic CFG problems.

        **Grammar format**: one variable per line, `|` for alternatives,
        `ε` or `epsilon` for the empty string. Variables start with an
        uppercase letter. Separate multi-character symbols with spaces.
        """
    )
    st.info(
        "Main algorithm: the pre* saturation procedure of Section 4 of the paper. "
        "Earley and the classical fixed-point algorithms are kept only as "
        "independent checks for comparison."
    )

tabs = st.tabs([
    "1 · Grammar",
    "2 · Automaton",
    "3 · Saturation (pre*)",
    "4 · Membership",
    "5 · Grammar properties",
    "6 · Parsing / derivation",
    "7 · Finiteness",
    "8 · Examples",
    "9 · Algorithm explanation",
])


# ============================================================
# Tab 1: Grammar input
# ============================================================
with tabs[0]:
    st.subheader("Enter or choose a grammar")

    st.selectbox("Choose an example", options=list(EXAMPLES), key="selected_example")
    st.caption(EXAMPLES[st.session_state["selected_example"]]["description"])

    col1, col2 = st.columns(2)
    col1.button("Load selected example", on_click=load_selected_example, width="stretch")
    col2.button("Reset", on_click=reset_grammar, width="stretch")

    st.text_area("Context-free grammar (first variable = start symbol)", height=160,
                 key="grammar_input")

# Parse the grammar once per rerun; every tab below uses it.
grammar = None
grammar_error = None
try:
    grammar = parse_grammar(st.session_state["grammar_input"])
except GrammarError as error:
    grammar_error = str(error)

with tabs[0]:
    if grammar_error:
        st.error(grammar_error)
    else:
        conversion = to_extended_cnf(grammar)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Variables", len(grammar.variables))
        m2.metric("Terminals", len(grammar.terminals))
        m3.metric("Productions", len(grammar.productions()))
        m4.metric("Start symbol", grammar.start)

        left, right = st.columns(2)
        with left:
            st.markdown("**Parsed production rules**")
            st.code(grammar_to_text(grammar), language=None)
        with right:
            st.markdown("**Extended CNF used by the algorithm** (A→BC, A→a, A→B, A→ε)")
            st.code(grammar_to_text(conversion.grammar), language=None)
            if conversion.helpers:
                st.caption("Helper variables added by the conversion: "
                           + ", ".join(sorted(conversion.helpers)))
            else:
                st.caption("The grammar is already in extended CNF — no helpers needed.")


def need_grammar() -> bool:
    """Show a message and return False when there is no valid grammar."""
    if grammar is None:
        st.warning("Enter a valid grammar in the **Grammar** tab first.")
        return False
    return True


# ============================================================
# Tab 2: Automaton input
# ============================================================
automaton = None
with tabs[1]:
    st.subheader("Target automaton A (regular language L over Σ = V ∪ T)")
    st.markdown(
        "The saturation algorithm computes **pre\\*(L)**: every string over variables and "
        "terminals that can derive some string of L. Pick a preset (built from the current "
        "grammar) or write your own automaton. Transition labels may be terminals **or** variables."
    )
    if need_grammar():
        preset = st.selectbox("Preset", AUTOMATON_PRESETS)
        word_text = "aabb"
        target_symbol = grammar.start
        if preset.startswith("Word"):
            word_text = st.text_input("Word w", value="aabb", key="preset_word")
        elif "X" in preset:
            target_symbol = st.selectbox("Variable X", sorted(grammar.variables))

        def build_preset() -> Automaton:
            """Construct the selected preset automaton for the current grammar."""
            terminals = sorted(grammar.terminals)
            if preset.startswith("Word"):
                return word_automaton(tokenize_word(grammar, word_text))
            if preset.startswith("T*  "):
                return universal_automaton(terminals)
            if preset.startswith("{ε}"):
                return epsilon_automaton()
            if preset.startswith("T* X"):
                return context_automaton(terminals, target_symbol)
            if preset.startswith("T+"):
                return pumping_automaton(terminals, target_symbol)
            return parse_automaton(FIGURE1_AUTOMATON)

        if st.button("Load preset into the editor"):
            st.session_state["automaton_input"] = automaton_to_text(build_preset())
            st.rerun()

        st.text_area(
            "Automaton definition",
            height=200,
            key="automaton_input",
            help="Format:\nstates: q0 q1\nstart: q0\nfinal: q1\nq0 a q1   (one transition per line)",
        )
        try:
            automaton = parse_automaton(st.session_state["automaton_input"])
            st.graphviz_chart(automaton_to_dot(automaton))
            st.caption(f"{len(automaton.states)} states, {len(automaton.transitions)} transitions. "
                       "Double circle = accepting state.")
        except AutomatonError as error:
            st.error(str(error))


# ============================================================
# Tab 3: Saturation algorithm
# ============================================================
with tabs[2]:
    st.subheader("Saturation algorithm — computing pre*(L)")
    if need_grammar() and automaton is None:
        st.warning("Enter a valid automaton in the **Automaton** tab first.")
    elif grammar is not None:
        result = pre_star(grammar, automaton)
        helpers = result.conversion.helpers

        derives = result.derives(grammar.start)
        message = (f"**{grammar.start} ∈ pre\\*(L)**: {grammar.start} can derive a string of L."
                   if derives else
                   f"**{grammar.start} ∉ pre\\*(L)**: {grammar.start} cannot derive any string of L.")
        (st.success if derives else st.error)(message)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("States (unchanged)", len(automaton.states))
        c2.metric("Transitions before", len(automaton.transitions))
        c3.metric("Transitions after", len(result.saturated.transitions))
        c4.metric("Worklist steps", len(result.steps))

        hide = st.checkbox("Hide transitions labelled by CNF helper variables", value=True,
                           disabled=not helpers)

        before, after = st.columns(2)
        with before:
            st.markdown("**Before: A**")
            st.graphviz_chart(automaton_to_dot(automaton))
        with after:
            st.markdown("**After: A_pre\\***  (blue = added by saturation)")
            st.graphviz_chart(automaton_to_dot(visible(result.saturated, helpers, hide),
                                               highlight=result.added))

        st.markdown("#### Step by step")
        st.caption("Each step moves one transition t from the worklist η into δ' (red), "
                   "then applies lines 8–15 of the algorithm to queue new transitions.")
        if result.steps:
            step_number = st.slider("Step", 0, len(result.steps), len(result.steps))
            shown = automaton.transitions | result.transitions_after(step_number)
            current = {result.steps[step_number - 1].transition} if step_number else set()
            st.graphviz_chart(automaton_to_dot(
                visible(automaton.copy_with(shown), helpers, hide),
                highlight=shown - automaton.transitions,
                emphasise=current,
            ))
            if step_number:
                step = result.steps[step_number - 1]
                st.markdown(f"**Step {step.number}** — examined "
                            f"`{format_transition(step.transition)}` "
                            f"({result.reasons[step.transition].describe()})")
                if step.queued:
                    for new in step.queued:
                        st.markdown(f"- queued `{format_transition(new)}` because "
                                    f"{result.reasons[new].describe()}")
                else:
                    st.markdown("- no new transition")
            else:
                st.markdown("**Step 0** — the input automaton, before the loop starts.")

        with st.expander("Initial worklist η (lines 1–3)"):
            st.dataframe(
                [{"transition": format_transition(t), "reason": result.reasons[t].describe()}
                 for t in result.initial_queue],
                hide_index=True, width="stretch",
            )
        with st.expander("Full trace of the while-loop"):
            st.dataframe(
                [{"step": s.number,
                  "examined t": format_transition(s.transition),
                  "newly queued": ", ".join(format_transition(n) for n in s.queued) or "—"}
                 for s in result.steps],
                hide_index=True, width="stretch",
            )
        with st.expander("Every added transition and its justification"):
            st.dataframe(
                [{"transition": format_transition(t),
                  "paper line": result.reasons[t].paper_line,
                  "reason": result.reasons[t].describe(),
                  "helper?": "yes" if t[1] in helpers else ""}
                 for t in sorted(result.added)],
                hide_index=True, width="stretch",
            )
        with st.expander("Measured operation counters"):
            st.json(result.stats)
            st.caption("binary_combinations counts executions of lines 12 and 15, the term "
                       "that dominates the O(p·s³) time bound in the paper.")


# ============================================================
# Tab 4: Membership
# ============================================================
with tabs[3]:
    st.subheader("Membership: is w ∈ L(G)?")
    st.markdown("Paper method: build the (n+1)-state automaton for {w}, compute pre\\*({w}) "
                "and check whether **(q0, S, qn)** was added. Earley is run as an independent check.")
    if need_grammar():
        word = st.text_input("Input string (ε or empty for the empty word)", value="aabb",
                             key="membership_word")
        tokens = tokenize_word(grammar, word)
        parse = parse_with_pre_star(grammar, tokens)
        sat = parse.saturation
        earley_accepted, _ = earley_membership(grammar, tokens)

        if parse.accepted:
            st.success(f"Accepted by pre*: (q0, {grammar.start}, q{len(tokens)}) ∈ A_pre*.")
        else:
            st.error(f"Rejected by pre*: (q0, {grammar.start}, q{len(tokens)}) ∉ A_pre*.")
        agree = "agrees" if earley_accepted == parse.accepted else "DISAGREES"
        st.caption(f"Earley recognizer: {'accepted' if earley_accepted else 'rejected'} "
                   f"— {agree} with pre*.  Tokens: {tokens}")

        st.markdown("**Saturated word automaton** (blue = added transitions)")
        st.graphviz_chart(automaton_to_dot(
            visible(sat.saturated, sat.conversion.helpers, True), highlight=sat.added))

        st.markdown("**What the transitions mean** — (qᵢ, A, qⱼ) ∈ A_pre\\* iff "
                    "A ⇒\\* wᵢ₊₁…wⱼ (the same information as a CYK table):")
        rows = []
        for i in range(len(tokens) + 1):
            for j in range(i, len(tokens) + 1):
                labels = sorted(x for (p, x, r) in sat.saturated.transitions
                                if p == f"q{i}" and r == f"q{j}" and x in grammar.variables)
                if labels:
                    rows.append({"from": f"q{i}", "to": f"q{j}",
                                 "substring": " ".join(tokens[i:j]) or "ε",
                                 "variables deriving it": ", ".join(labels)})
        if rows:
            st.dataframe(rows, hide_index=True, width="stretch")
        else:
            st.caption("No variable derives any substring.")


# ============================================================
# Tab 5: Grammar properties
# ============================================================
with tabs[4]:
    st.subheader("Grammar properties via pre*")
    if need_grammar():
        framework = analyze_with_pre_star(grammar)
        classical = analyze_grammar(grammar)

        if framework["empty"]:
            st.warning(f"L(G) = ∅ : {grammar.start} ∉ pre*(T*).")
        else:
            st.success(f"L(G) ≠ ∅ : {grammar.start} ∈ pre*(T*).")

        rows = [
            ("Nullable", "A ∈ pre*({ε})", "1 state, 1 saturation", "nullable"),
            ("Productive", "A ∈ pre*(T*)", "1 state, 1 saturation", "productive"),
            ("Reachable", "S ∈ pre*(Σ*AΣ*)", "2 states, 1 saturation per A", "reachable"),
            ("Reachable with terminal context", "S ∈ pre*(T*AT*)",
             "2 states, 1 saturation per A", "context_reachable"),
            ("Useful", "productive ∩ terminal-context reachable", "combination", "useful"),
        ]
        for title, test, cost, key in rows:
            st.markdown(f"**{title}** — test: `{test}` ({cost})")
            show_set(framework[key])

        st.markdown("#### Cross-check with the classical textbook algorithms")
        comparison = []
        for key in ("nullable", "productive", "reachable", "empty"):
            same = framework[key] == classical[key]
            comparison.append({
                "property": key,
                "pre* framework": format_answer(framework[key]),
                "classical fixed point": format_answer(classical[key]),
                "match": "✅" if same else "❌",
            })
        st.dataframe(comparison, hide_index=True, width="stretch")
        st.caption("“Reachable” is textbook reachability (S ⇒* αAβ). The paper's T*AT* test is "
                   "stronger: it also requires the context of A to be able to become terminals, "
                   "which is exactly what is needed for usefulness.")


# ============================================================
# Tab 6: Parsing / derivation
# ============================================================
with tabs[5]:
    st.subheader("Parsing: from saturation reasons to a derivation")
    st.markdown("Every transition stores the production and the transitions that justified it. "
                "Starting from (q0, S, qn) and following these reasons gives a parse tree "
                "(Section 5). Helper variables of the CNF conversion are removed, so the tree "
                "uses **your original grammar**.")
    if need_grammar():
        word = st.text_input("Word to parse", value="aabb", key="parse_word")
        tokens = tokenize_word(grammar, word)
        parsed = parse_with_pre_star(grammar, tokens)
        if not parsed.accepted:
            st.error("The word is not in L(G), so there is no derivation.")
        else:
            st.success("Derivation found.")
            tree_col, derivation_col = st.columns(2)
            with tree_col:
                st.markdown("**Parse tree**")
                st.graphviz_chart(tree_to_dot(parsed.tree))
                with st.expander("Text form"):
                    st.code(tree_to_text(parsed.tree), language=None)
            with derivation_col:
                st.markdown("**Leftmost derivation**")
                st.code("\n".join(("   " if i == 0 else "⇒  ") + (" ".join(form) or "ε")
                                  for i, form in enumerate(parsed.derivation)), language=None)
            st.caption("For an ambiguous grammar this is ONE of the possible parse trees — "
                       "the one justified by the first reason recorded for each transition.")


# ============================================================
# Tab 7: Finiteness
# ============================================================
with tabs[6]:
    st.subheader("Finiteness: is L(G) finite?")
    st.markdown(
        "Section 5: (1) remove useless variables; (2) L(G) is infinite iff some variable A "
        "satisfies A ⇒\\* uAv with u, v ∈ T\\* and uv ≠ ε, i.e. **A ∈ pre\\*(T⁺AT\\* ∪ T\\*AT⁺)**. "
        "Step (1) is an extra step (grammar reduction) on top of saturation."
    )
    if need_grammar():
        outcome = analyze_finiteness(grammar)
        if outcome.empty:
            st.info("L(G) is empty, hence finite.")
        elif outcome.finite:
            st.success("L(G) is FINITE.")
        else:
            st.warning("L(G) is INFINITE.")

        st.markdown("**Useful variables**")
        show_set(outcome.useful)
        if outcome.reduced is not None:
            st.markdown("**Reduced grammar** (useless variables removed)")
            st.code(grammar_to_text(outcome.reduced), language=None)
            st.dataframe(
                [{"variable A": v, "A ∈ pre*(T⁺AT* ∪ T*AT⁺)?": "yes" if p else "no"}
                 for v, p in outcome.pumpable.items()],
                hide_index=True, width="stretch",
            )
        if outcome.witness_derivation:
            st.markdown(f"**Witness** — a derivation {outcome.witness_variable} ⇒\\* u "
                        f"{outcome.witness_variable} v with uv ≠ ε, rebuilt from the saturation:")
            st.code(" ⇒ ".join(" ".join(f) for f in outcome.witness_derivation), language=None)
        if outcome.reduced is not None:
            with st.expander("Show the 4-state automaton for T⁺AT* ∪ T*AT⁺"):
                chosen = st.selectbox("A =", sorted(outcome.reduced.variables), key="pump_var")
                st.graphviz_chart(automaton_to_dot(
                    pumping_automaton(sorted(outcome.reduced.terminals), chosen)))


# ============================================================
# Tab 8: Examples
# ============================================================
with tabs[7]:
    st.subheader("Examples with expected and actual outputs")
    st.markdown("Expected answers were worked out by hand; actual answers are computed now by "
                "the implementation (the same cases as `python examples/run_examples.py`).")
    summary = []
    for index, case in enumerate(EXAMPLE_CASES):
        outcome = run_case(case)
        summary.append({"#": index + 1, "example": case["title"],
                        "expected": format_answer(case["expected"]),
                        "actual": format_answer(outcome["actual"]),
                        "status": "✅ PASS" if outcome["passed"] else "❌ FAIL"})
    st.dataframe(summary, hide_index=True, width="stretch")

    for index, case in enumerate(EXAMPLE_CASES):
        with st.expander(f"{index + 1}. {case['title']}"):
            outcome = run_case(case)
            left, right = st.columns(2)
            left.markdown("**Grammar**")
            left.code(case["grammar"], language=None)
            right.markdown("**Automaton used**")
            right.code(outcome["automaton_text"], language=None)
            if "input" in case:
                st.markdown(f"**Input:** {case['input']}")
            st.markdown(f"**Expected:** {format_answer(case['expected'])} &nbsp; "
                        f"**Actual:** {format_answer(outcome['actual'])}")
            st.caption(case["explanation"])
            if outcome["details"]:
                st.code(outcome["details"], language=None)
            st.button("Load into editors", key=f"load_case_{index}",
                      on_click=load_example_case, args=(index,))


# ============================================================
# Tab 9: Algorithm explanation
# ============================================================
with tabs[8]:
    st.subheader("How the algorithm works")
    st.markdown(
        r"""
**Predecessors.** For a grammar G and a set L of strings over Σ = V ∪ T,
pre\*(L) = { α ∈ Σ\* | α ⇒\* β for some β ∈ L }. Book and Otto showed that if L is
regular, pre\*(L) is regular too.

**Saturation rule (Section 3).** Start with an automaton for L and repeat until nothing changes:

> If A → β ∈ P and q —β→ q' in the current automaton, add the transition (q, A, q').

No states are added; only variable-labelled transitions are added. The procedure stops because
there are at most |Q|·|Σ|·|Q| transitions. Lemmas 1 and 2 of the paper prove the result accepts exactly pre\*(L).

**Efficient algorithm (Section 4)** — grammar in extended CNF (A→BC, A→a, A→B, A→ε):
```
 1  δ' ← ∅;  η ← δ
 2  for all A → a ∈ P, (q, a, q') ∈ δ:  η ← η ∪ {(q, A, q')}
 3  for all A → ε ∈ P, q ∈ Q:           η ← η ∪ {(q, A, q)}
 4  while η ≠ ∅:
 5      remove t = (q, B, q') from η
 6      if t ∉ δ':
 7          δ' ← δ' ∪ {t}
 8          for all A → B ∈ P:                          η ← η ∪ {(q, A, q')}
10          for all A → BC ∈ P, (q', C, q'') ∈ δ':      η ← η ∪ {(q, A, q'')}
13          for all A → CB ∈ P, (q'', C, q) ∈ δ':       η ← η ∪ {(q'', A, q')}
17  return (Q, Σ, δ', q0, F)
```
In this project: `cfg_analyzer/saturation.py → saturate()`. η is a FIFO queue, δ' is a set,
a second set prevents duplicate entries in η, productions are indexed by their right-side
symbols (B_chain, B_front, B_back) and the Back/Front sets of Section 4 index δ'.

**Applications (Section 5)**

| Problem | Automaton for L | Question |
|---|---|---|
| Membership of w | {w}, n+1 states | S ∈ pre\*({w}) |
| Parsing | {w} + stored reasons | follow reasons from (q0, S, qn) |
| Nullable | {ε}, 1 state | A ∈ pre\*({ε}) |
| Productive / emptiness | T\*, 1 state | A ∈ pre\*(T\*) / S ∉ pre\*(T\*) |
| Useful | T\*AT\*, 2 states (per A) | S ∈ pre\*(T\*AT\*) and A productive |
| Finiteness | T⁺AT\* ∪ T\*AT⁺ (per A) | A ∈ pre\*(…) in the reduced grammar |

**Complexity stated in the paper:** O(p·s³) time and O(p·s²) space (p = size of the productions,
s = number of states); O(p·s²) time for unambiguous grammars. This implementation follows the
data-structure design that gives these bounds, but uses Python sets and dicts (expected O(1)
operations, not the paper's bit arrays) and has not been benchmarked against the bounds.
        """
    )
