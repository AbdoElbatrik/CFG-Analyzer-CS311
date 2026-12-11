# ------------------------------------------------------------
# Run every example case and print / save the results.
#
#   python examples/run_examples.py
#
# Output is also written to examples/sample_output.txt.
# ------------------------------------------------------------

import sys
from pathlib import Path

# Allow running this file directly from the project root or from examples/.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from examples.example_cases import EXAMPLE_CASES, format_answer, run_case  # noqa: E402


def main() -> int:
    """Run all examples; return the number of failures (0 = all as expected)."""
    lines: list[str] = []
    failures = 0

    for number, case in enumerate(EXAMPLE_CASES, 1):
        outcome = run_case(case)
        failures += not outcome["passed"]
        lines += [
            "=" * 70,
            f"Example {number}: {case['title']}",
            "=" * 70,
            f"Application : {case['application']}",
            "Grammar     :",
            *("  " + line for line in case["grammar"].splitlines()),
            "Automaton   :",
            *("  " + line for line in outcome["automaton_text"].splitlines()),
        ]
        if "input" in case:
            lines.append(f"Input       : {case['input']}")
        lines += [
            f"Expected    : {format_answer(case['expected'])}",
            f"Actual      : {format_answer(outcome['actual'])}",
            f"Status      : {'PASS' if outcome['passed'] else 'FAIL'}",
            f"Why         : {case['explanation']}",
        ]
        if outcome["details"]:
            lines.append("Details     :")
            lines += ["  " + line.strip() for line in outcome["details"].splitlines()]
        lines.append("")

    lines.append(f"{len(EXAMPLE_CASES) - failures}/{len(EXAMPLE_CASES)} examples gave the expected result.")
    report = "\n".join(lines)

    sys.stdout.reconfigure(encoding="utf-8")
    print(report)
    (PROJECT_ROOT / "examples" / "sample_output.txt").write_text(report + "\n", encoding="utf-8")
    return failures


if __name__ == "__main__":
    sys.exit(main())
