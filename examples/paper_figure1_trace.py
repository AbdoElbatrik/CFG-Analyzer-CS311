# ------------------------------------------------------------
# Step-by-step trace of the saturation algorithm on the paper's
# Figure 1 example (or on any grammar/automaton given as files).
#
#   python examples/paper_figure1_trace.py
#
# Output is also written to examples/paper_figure1_trace.txt.
# ------------------------------------------------------------

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from cfg_analyzer.automaton import automaton_to_text, parse_automaton  # noqa: E402
from cfg_analyzer.grammar import grammar_to_text, parse_grammar  # noqa: E402
from cfg_analyzer.saturation import format_transition, pre_star  # noqa: E402

GRAMMAR = "A -> a | B B\nB -> A B | b"
AUTOMATON = "states: q0 q1 q2\nstart: q0\nfinal: q2\nq0 a q1\nq1 b q2\nq2 a q1"


def trace(grammar_text: str, automaton_text: str) -> str:
    """Run the saturation and describe every step of the worklist loop."""
    grammar = parse_grammar(grammar_text)
    automaton = parse_automaton(automaton_text)
    result = pre_star(grammar, automaton)

    out = [
        "Grammar (extended CNF used by the algorithm):",
        *("  " + line for line in grammar_to_text(result.grammar).splitlines()),
        "",
        "Input automaton A:",
        *("  " + line for line in automaton_text.splitlines()),
        "",
        "Lines 1-3 — initial worklist η:",
    ]
    for t in result.initial_queue:
        out.append(f"  {format_transition(t):<16} {result.reasons[t].describe()}")

    out += ["", "Lines 4-15 — worklist loop (one row per transition moved into δ'):"]
    for step in result.steps:
        out.append(f"  Step {step.number:>2}: examine {format_transition(step.transition)}")
        if step.queued:
            for new in step.queued:
                out.append(f"           + queue {format_transition(new):<16} because {result.reasons[new].describe()}")
        else:
            out.append("           (no new transition)")

    out += [
        "",
        "Line 17 — result A_pre*:",
        *("  " + line for line in automaton_to_text(result.saturated).splitlines()),
        "",
        "Added transitions (compare with Figure 1, right):",
        *("  " + format_transition(t) for t in sorted(result.added)),
        "",
        "Measured counters: " + ", ".join(f"{k} = {v}" for k, v in result.stats.items()),
    ]
    return "\n".join(out)


if __name__ == "__main__":
    report = trace(GRAMMAR, AUTOMATON)
    sys.stdout.reconfigure(encoding="utf-8")
    print(report)
    (PROJECT_ROOT / "examples" / "paper_figure1_trace.txt").write_text(report + "\n", encoding="utf-8")
