# ------------------------------------------------------------
# Finite automata over Σ = V ∪ T
#
# The paper (Section 2) represents a regular set of strings over
# variables AND terminals by an automaton A = (Q, Σ, δ, q0, F).
# Transitions are triples (q, X, q') where X is one symbol of Σ.
# There are no ε-transitions.
#
# This module provides:
#   * the Automaton data structure and its acceptance test;
#   * a small text format so users can type an automaton;
#   * builders for the specific regular languages used in
#     Section 5 of the paper ({w}, T*, {ε}, T*AT*, T+AT* ∪ T*AT+).
# ------------------------------------------------------------

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Sequence

# A transition (q, X, q'): from state q, reading symbol X, go to state q'.
Transition = tuple[str, str, str]


class AutomatonError(ValueError):
    """Raised when an automaton description is invalid."""


@dataclass
class Automaton:
    """
    A nondeterministic finite automaton without ε-transitions.

    states       ordered list of state names (order is only for display)
    start        the initial state q0
    finals       the set F of accepting states
    transitions  the transition relation δ as a set of (q, X, q') triples
    """

    states: list[str]
    start: str
    finals: set[str]
    transitions: set[Transition] = field(default_factory=set)

    def __post_init__(self) -> None:
        """Check that every state mentioned is actually declared."""
        known = set(self.states)
        if self.start not in known:
            raise AutomatonError(f"Start state '{self.start}' is not declared.")
        for state in self.finals:
            if state not in known:
                raise AutomatonError(f"Final state '{state}' is not declared.")
        for source, symbol, target in self.transitions:
            if source not in known or target not in known:
                raise AutomatonError(
                    f"Transition ({source}, {symbol}, {target}) uses an undeclared state."
                )

    def alphabet(self) -> set[str]:
        """Return the set of symbols that label at least one transition."""
        return {symbol for _, symbol, _ in self.transitions}

    def accepts(self, word: Sequence[str]) -> bool:
        """
        Return True if the automaton accepts the given sequence of symbols.

        Standard subset simulation: keep the set of states reachable after
        reading each prefix of the word (q0 --w--> q in the paper's notation).
        """
        current = {self.start}
        for symbol in word:
            current = {
                target
                for source, label, target in self.transitions
                if source in current and label == symbol
            }
            if not current:
                return False
        return bool(current & self.finals)

    def copy_with(self, transitions: set[Transition]) -> "Automaton":
        """Return an automaton with the same states but a different δ."""
        return Automaton(list(self.states), self.start, set(self.finals), set(transitions))


# ------------------------------------------------------------
# Text format
#
#   states: q0 q1 q2
#   start: q0
#   final: q2
#   q0 a q1          <- one transition per line: source symbol target
#   q1 b q2
# ------------------------------------------------------------

def parse_automaton(text: str) -> Automaton:
    """Parse the text format shown above into an Automaton."""
    states: list[str] | None = None
    start: str | None = None
    finals: set[str] | None = None
    transitions: set[Transition] = set()

    for line_number, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        lowered = line.lower()
        if lowered.startswith("states:"):
            states = line.split(":", 1)[1].split()
        elif lowered.startswith("start:"):
            parts = line.split(":", 1)[1].split()
            if len(parts) != 1:
                raise AutomatonError(f"Line {line_number}: give exactly one start state.")
            start = parts[0]
        elif lowered.startswith(("final:", "finals:")):
            finals = set(line.split(":", 1)[1].split())
        else:
            parts = line.split()
            if len(parts) != 3:
                raise AutomatonError(
                    f"Line {line_number}: a transition must look like 'q0 a q1'."
                )
            transitions.add((parts[0], parts[1], parts[2]))

    if not states:
        raise AutomatonError("Missing 'states:' line.")
    if start is None:
        raise AutomatonError("Missing 'start:' line.")
    if finals is None:
        raise AutomatonError("Missing 'final:' line (it may be empty, but must exist).")

    return Automaton(states, start, finals, transitions)


def automaton_to_text(automaton: Automaton) -> str:
    """Render an automaton in the text format accepted by parse_automaton."""
    lines = [
        "states: " + " ".join(automaton.states),
        f"start: {automaton.start}",
        "final: " + " ".join(s for s in automaton.states if s in automaton.finals),
    ]
    order = {state: index for index, state in enumerate(automaton.states)}
    for source, symbol, target in sorted(
        automaton.transitions, key=lambda t: (order[t[0]], order[t[2]], t[1])
    ):
        lines.append(f"{source} {symbol} {target}")
    return "\n".join(lines)


# ------------------------------------------------------------
# Builders for the regular languages used in Section 5
# ------------------------------------------------------------

def word_automaton(tokens: Sequence[str]) -> Automaton:
    """
    Automaton for the single word {w}, w = w1 ... wn (used for membership).

    States q0 ... qn, transitions (q_{i-1}, w_i, q_i), final state qn.
    It has n + 1 states, as stated in the paper.
    """
    states = [f"q{i}" for i in range(len(tokens) + 1)]
    transitions = {(states[i], token, states[i + 1]) for i, token in enumerate(tokens)}
    return Automaton(states, states[0], {states[-1]}, transitions)


def epsilon_automaton() -> Automaton:
    """Automaton for {ε}: one accepting state and no transitions (nullable test)."""
    return Automaton(["q"], "q", {"q"}, set())


def universal_automaton(symbols: Iterable[str]) -> Automaton:
    """
    Automaton for X* over the given symbols: one accepting state with a loop
    for every symbol. With symbols = T this is T* (productivity/emptiness test).
    """
    return Automaton(["q"], "q", {"q"}, {("q", s, "q") for s in symbols})


def context_automaton(context_symbols: Iterable[str], target: str) -> Automaton:
    """
    Automaton for X* target X*  (exactly one occurrence of `target` is required
    between the two loops; other occurrences are allowed only if target ∈ X).

    With X = T this is the paper's T*AT* (reachability with terminal context);
    with X = Σ it recognises every sentential form that contains A.
    Two states, as in the paper.
    """
    context = list(context_symbols)
    transitions = {("p", s, "p") for s in context}
    transitions |= {("r", s, "r") for s in context}
    transitions.add(("p", target, "r"))
    return Automaton(["p", "r"], "p", {"r"}, transitions)


def pumping_automaton(terminals: Iterable[str], target: str) -> Automaton:
    """
    Automaton for T+ A T*  ∪  T* A T+  (used in the finiteness test).

    It accepts strings u A v with u, v ∈ T* and uv ≠ ε. States:
        p0  nothing read yet
        p1  at least one terminal read before A
        r0  A read, no terminal read yet at all (must still read one)
        r1  A read and at least one terminal read somewhere  (accepting)
    """
    terminal_list = list(terminals)
    transitions: set[Transition] = set()
    for t in terminal_list:
        transitions.add(("p0", t, "p1"))
        transitions.add(("p1", t, "p1"))
        transitions.add(("r0", t, "r1"))
        transitions.add(("r1", t, "r1"))
    transitions.add(("p0", target, "r0"))
    transitions.add(("p1", target, "r1"))
    return Automaton(["p0", "p1", "r0", "r1"], "p0", {"r1"}, transitions)


# ------------------------------------------------------------
# Visualisation helper (Graphviz DOT text, rendered by Streamlit)
# ------------------------------------------------------------

def _dot_escape(text: str) -> str:
    """Escape a string for use inside a double-quoted DOT label."""
    return text.replace("\\", "\\\\").replace('"', '\\"')


def automaton_to_dot(
    automaton: Automaton,
    highlight: set[Transition] | None = None,
    emphasise: set[Transition] | None = None,
) -> str:
    """
    Produce Graphviz DOT text for an automaton.

    Parallel transitions between the same two states are merged into one
    edge with a comma-separated label, as in Figure 1 of the paper.
    `highlight` transitions (e.g. those added by saturation) are drawn in a
    separate coloured edge; `emphasise` transitions (e.g. the one processed in
    the current step) are drawn bold in a third colour.
    """
    highlight = highlight or set()
    emphasise = emphasise or set()

    # Group labels by (source, target, style group).
    groups: dict[tuple[str, str, int], list[str]] = {}
    for source, symbol, target in automaton.transitions:
        t = (source, symbol, target)
        group = 2 if t in emphasise else 1 if t in highlight else 0
        groups.setdefault((source, target, group), []).append(symbol)

    lines = [
        "digraph automaton {",
        "  rankdir=LR;",
        '  node [shape=circle, fontname="Helvetica"];',
        '  edge [fontname="Helvetica"];',
        '  __start [shape=point, label=""];',
    ]
    for state in automaton.states:
        shape = "doublecircle" if state in automaton.finals else "circle"
        lines.append(f'  "{_dot_escape(state)}" [shape={shape}];')
    lines.append(f'  __start -> "{_dot_escape(automaton.start)}";')

    styles = {
        0: 'color="black"',
        1: 'color="#1f77b4", fontcolor="#1f77b4"',
        2: 'color="#d62728", fontcolor="#d62728", penwidth=2.5',
    }
    for (source, target, group), symbols in sorted(groups.items()):
        label = ", ".join(sorted(symbols))
        lines.append(
            f'  "{_dot_escape(source)}" -> "{_dot_escape(target)}" '
            f'[label="{_dot_escape(label)}", {styles[group]}];'
        )
    lines.append("}")
    return "\n".join(lines)
