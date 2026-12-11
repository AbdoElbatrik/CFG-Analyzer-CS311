# ------------------------------------------------------------
# Computing pre*(L) by automaton saturation
#
# This is the main contribution of the paper:
#   Esparza, Rossmanith, Schwoon,
#   "A Uniform Framework for Problems on Context-Free Grammars".
#
# Given a grammar G and an automaton A accepting a regular set L of
# strings over Σ = V ∪ T, we compute an automaton A_pre* accepting
#
#       pre*(L) = { α ∈ Σ* | α ⇒* β for some β ∈ L }
#
# using the SATURATION RULE of Section 3:
#
#   If A -> β ∈ P and q --β--> q' in the current automaton,
#   add a transition (q, A, q').
#
# No new states are created; only transitions labelled with
# variables are added; we stop when nothing new can be added.
#
# Two implementations are provided:
#   * saturate()          — the efficient worklist algorithm of
#                           Section 4 (grammar in extended CNF);
#   * saturate_by_rule()  — a direct, slow application of the rule
#                           above (any grammar). It is used only as a
#                           reference to test saturate() against.
# ------------------------------------------------------------

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field

from cfg_analyzer.automaton import Automaton, Transition
from cfg_analyzer.cnf import CNFConversion, is_extended_cnf, to_extended_cnf
from cfg_analyzer.grammar import Grammar, RightSide, format_production


def format_transition(transition: Transition) -> str:
    """Render a transition as '(q, X, q')'."""
    return "(" + ", ".join(transition) + ")"


@dataclass(frozen=True)
class Reason:
    """
    Why a transition belongs to A_pre* (Section 5, "Parsing": every added
    transition is annotated with the production and states that justified it).

    kind        'initial'  — already in δ                      (paper line 1)
                'terminal' — A -> a and (q, a, q') ∈ δ         (paper line 2)
                'epsilon'  — A -> ε, so (q, A, q) for every q  (paper line 3)
                'unit'     — A -> B and (q, B, q') ∈ δ'        (paper line 9)
                'binary'   — A -> B C, (q, B, q'') and (q'', C, q') ∈ δ'
                                                               (paper line 12 or 15)
    production  the production used (None for 'initial')
    premises    the transitions that matched the right side of the production
    paper_line  the line of the paper's pseudocode that added the transition
    """

    kind: str
    production: tuple[str, RightSide] | None
    premises: tuple[Transition, ...]
    paper_line: int

    def describe(self) -> str:
        """A one-line human-readable explanation."""
        if self.kind == "initial":
            return "in the input automaton δ (line 1)"
        rule = format_production(*self.production)
        if self.kind == "epsilon":
            return f"{rule} (line 3)"
        matched = " · ".join(format_transition(p) for p in self.premises)
        return f"{rule} and {matched} (line {self.paper_line})"


@dataclass
class SaturationStep:
    """One iteration of the while-loop that actually added a transition to δ'."""

    number: int
    transition: Transition          # t, moved from η into δ'
    queued: list[Transition]        # transitions newly put into η because of t


@dataclass
class SaturationResult:
    """Everything produced by one run of the saturation algorithm."""

    grammar: Grammar                         # the extended-CNF grammar actually used
    original: Automaton                      # the input automaton A
    saturated: Automaton                     # A_pre*  (same states, δ' instead of δ)
    reasons: dict[Transition, Reason]        # justification of every transition
    initial_queue: list[Transition]          # η after lines 1–3
    steps: list[SaturationStep]              # one entry per transition added to δ'
    stats: dict[str, int]                    # operation counters (measured, not estimated)
    conversion: CNFConversion | None = field(default=None)

    @property
    def added(self) -> set[Transition]:
        """Transitions of A_pre* that were not in A."""
        return self.saturated.transitions - self.original.transitions

    def derives(self, symbol: str) -> bool:
        """
        Is the one-symbol string `symbol` in pre*(L)?

        That is the case iff A_pre* has a transition (q0, symbol, f) with f final.
        For symbol = S this answers "S ⇒* β for some β ∈ L".
        """
        return any(
            (self.saturated.start, symbol, final) in self.saturated.transitions
            for final in self.saturated.finals
        )

    def transitions_after(self, step_count: int) -> set[Transition]:
        """δ' after the first `step_count` iterations (for step-by-step display)."""
        return {step.transition for step in self.steps[:step_count]}


def saturate(grammar: Grammar, automaton: Automaton) -> SaturationResult:
    """
    The pre* algorithm of Section 4 of the paper.

    Input : a grammar in extended CNF and an automaton A = (Q, Σ, δ, q0, F).
    Output: A_pre* = (Q, Σ, δ', q0, F).

    The comments "Line n" refer to the numbered pseudocode in the paper.
    """
    if not is_extended_cnf(grammar):
        raise ValueError(
            "saturate() needs a grammar in extended CNF; use pre_star() to convert first."
        )

    # --------------------------------------------------------
    # Preparation (Section 4, complexity paragraph): index the productions
    # by the symbol that a processed transition t = (q, B, q') carries, so
    # that each loop below only visits the relevant productions.
    #   chain[B] = [A ...]       for A -> B      ("B_chain")
    #   front[B] = [(A, C) ...]  for A -> B C    ("B_front", B is first)
    #   back[B]  = [(A, C) ...]  for A -> C B    ("B_back",  B is second)
    # --------------------------------------------------------
    terminal_rules: dict[str, list[str]] = defaultdict(list)   # a -> [A] for A -> a
    epsilon_rules: list[str] = []                               # [A]     for A -> ε
    chain: dict[str, list[str]] = defaultdict(list)
    front: dict[str, list[tuple[str, str]]] = defaultdict(list)
    back: dict[str, list[tuple[str, str]]] = defaultdict(list)

    for left_side, right_side in grammar.productions():
        if len(right_side) == 0:
            epsilon_rules.append(left_side)
        elif len(right_side) == 1 and right_side[0] in grammar.variables:
            chain[right_side[0]].append(left_side)
        elif len(right_side) == 1:
            terminal_rules[right_side[0]].append(left_side)
        else:
            first, second = right_side
            front[first].append((left_side, second))
            back[second].append((left_side, first))

    # --------------------------------------------------------
    # Data structures
    #   delta_prime  δ' : transitions known to be in A_pre* and already examined
    #   eta          η  : transitions known to be in A_pre*, still to examine
    #   ever_queued     : every transition ever put into η. The paper uses a
    #                     second bit-array for this, so η never holds duplicates.
    #   successors[(q', C)]   = [q'' ...]  with (q', C, q'') ∈ δ'   ("Back(q', C)")
    #   predecessors[(C, q)]  = [q'' ...]  with (q'', C, q) ∈ δ'    ("Front(C, q)")
    # The paper suggests a stack for η; we use a FIFO queue so the
    # step-by-step trace is easier to follow. Any order gives the same
    # result (the correctness proof does not depend on the order).
    # --------------------------------------------------------
    delta_prime: set[Transition] = set()
    eta: deque[Transition] = deque()
    ever_queued: set[Transition] = set()
    successors: dict[tuple[str, str], list[str]] = defaultdict(list)
    predecessors: dict[tuple[str, str], list[str]] = defaultdict(list)
    reasons: dict[Transition, Reason] = {}

    stats = {
        "worklist_pops": 0,
        "unit_applications": 0,        # executions of line 9
        "binary_combinations": 0,      # executions of lines 12 and 15
        "duplicates_avoided": 0,       # pushes rejected because already queued once
    }

    def push(transition: Transition, reason: Reason) -> bool:
        """η ← η ∪ {transition}, unless it was already queued once."""
        if transition in ever_queued:
            stats["duplicates_avoided"] += 1
            return False
        ever_queued.add(transition)
        reasons[transition] = reason      # the first justification is kept
        eta.append(transition)
        return True

    # Fixed display order for the input transitions (makes traces reproducible).
    state_order = {state: index for index, state in enumerate(automaton.states)}
    input_transitions = sorted(
        automaton.transitions, key=lambda t: (state_order[t[0]], state_order[t[2]], t[1])
    )

    # Line 1: δ' ← ∅ ; η ← δ
    for t in input_transitions:
        push(t, Reason("initial", None, (), 1))

    # Line 2: for all A -> a ∈ P and (q, a, q') ∈ δ, add (q, A, q') to η.
    # Done once: the algorithm never adds transitions labelled by terminals.
    for q, symbol, q_target in input_transitions:
        for left_side in terminal_rules.get(symbol, []):
            push((q, left_side, q_target),
                 Reason("terminal", (left_side, (symbol,)), ((q, symbol, q_target),), 2))

    # Line 3: for all A -> ε ∈ P and q ∈ Q, add (q, A, q) to η.
    for left_side in epsilon_rules:
        for q in automaton.states:
            push((q, left_side, q), Reason("epsilon", (left_side, ()), (), 3))

    initial_queue = list(eta)
    steps: list[SaturationStep] = []

    # Line 4: while η ≠ ∅
    while eta:
        # Line 5: remove t = (q, B, q') from η
        t = eta.popleft()
        stats["worklist_pops"] += 1
        q, symbol_b, q_target = t

        # Line 6: if t ∉ δ'. (Always true here because ever_queued prevents
        # duplicates in η, but kept to mirror the paper.)
        if t in delta_prime:
            continue

        # Line 7: δ' ← δ' ∪ {t}, and keep the Back/Front indexes up to date.
        delta_prime.add(t)
        successors[(q, symbol_b)].append(q_target)
        predecessors[(symbol_b, q_target)].append(q)
        queued_now: list[Transition] = []

        # Lines 8–9: for all A -> B ∈ P, add (q, A, q').
        for left_side in chain.get(symbol_b, []):
            stats["unit_applications"] += 1
            new = (q, left_side, q_target)
            if push(new, Reason("unit", (left_side, (symbol_b,)), (t,), 9)):
                queued_now.append(new)

        # Lines 10–12: for all A -> B C ∈ P and (q', C, q'') ∈ δ', add (q, A, q'').
        # t matches B; we look for a C-transition leaving q'.
        for left_side, symbol_c in front.get(symbol_b, []):
            for q_end in successors.get((q_target, symbol_c), []):
                stats["binary_combinations"] += 1
                new = (q, left_side, q_end)
                reason = Reason("binary", (left_side, (symbol_b, symbol_c)),
                                (t, (q_target, symbol_c, q_end)), 12)
                if push(new, reason):
                    queued_now.append(new)

        # Lines 13–15: for all A -> C B ∈ P and (q'', C, q) ∈ δ', add (q'', A, q').
        # t matches B (the second symbol); we look for a C-transition entering q.
        for left_side, symbol_c in back.get(symbol_b, []):
            for q_begin in predecessors.get((symbol_c, q), []):
                stats["binary_combinations"] += 1
                new = (q_begin, left_side, q_target)
                reason = Reason("binary", (left_side, (symbol_c, symbol_b)),
                                ((q_begin, symbol_c, q), t), 15)
                if push(new, reason):
                    queued_now.append(new)

        steps.append(SaturationStep(len(steps) + 1, t, queued_now))

    # Line 17: return (Q, Σ, δ', q0, F)
    stats["result_transitions"] = len(delta_prime)
    stats["added_transitions"] = len(delta_prime - automaton.transitions)
    return SaturationResult(
        grammar=grammar,
        original=automaton,
        saturated=automaton.copy_with(delta_prime),
        reasons=reasons,
        initial_queue=initial_queue,
        steps=steps,
        stats=stats,
    )


def pre_star(grammar: Grammar, automaton: Automaton) -> SaturationResult:
    """
    Compute A_pre* for ANY context-free grammar.

    The grammar is first converted to extended CNF (cnf.py); the conversion
    is attached to the result so callers can tell helper variables apart.
    """
    conversion = to_extended_cnf(grammar)
    result = saturate(conversion.grammar, automaton)
    result.conversion = conversion
    return result


# ------------------------------------------------------------
# Reference implementation of the Section 3 procedure
# ------------------------------------------------------------

def _states_reached(transitions: set[Transition], start: str, word: RightSide) -> set[str]:
    """All q' with start --word--> q' using the given transitions."""
    current = {start}
    for symbol in word:
        current = {t for s, x, t in transitions if s in current and x == symbol}
    return current


def saturate_by_rule(grammar: Grammar, automaton: Automaton) -> set[Transition]:
    """
    Apply the Section 3 saturation rule directly until nothing changes:

        if A -> β ∈ P and q --β--> q', add (q, A, q').

    Works for any grammar (no normal form needed) but is much slower.
    Used in the tests to confirm that saturate() computes the same set.
    """
    transitions = set(automaton.transitions)
    changed = True
    while changed:
        changed = False
        for left_side, right_side in grammar.productions():
            for q in automaton.states:
                for q_target in _states_reached(transitions, q, right_side):
                    if (q, left_side, q_target) not in transitions:
                        transitions.add((q, left_side, q_target))
                        changed = True
    return transitions
