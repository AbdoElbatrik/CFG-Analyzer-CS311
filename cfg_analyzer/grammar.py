# ------------------------------------------------------------
# Grammar parser
# Converts the text entered by the user into a Grammar object.
# ------------------------------------------------------------

from __future__ import annotations

from dataclasses import dataclass
from collections import defaultdict

# A right-hand side is a tuple of symbols; the empty tuple stands for ε.
RightSide = tuple[str, ...]


class GrammarError(ValueError):
    """Raised when the grammar text has an invalid format."""


@dataclass
class Grammar:
    """Stores the main components of a context-free grammar."""

    start: str
    variables: set[str]
    terminals: set[str]
    rules: dict[str, list[RightSide]]

    def productions(self) -> list[tuple[str, RightSide]]:
        """Return every production as a (left side, right side) pair, in input order."""
        return [
            (left_side, right_side)
            for left_side, alternatives in self.rules.items()
            for right_side in alternatives
        ]

    def symbols(self) -> set[str]:
        """Return Σ = V ∪ T, the full alphabet of sentential forms."""
        return self.variables | self.terminals


def format_right_side(right_side: RightSide) -> str:
    """Render a right-hand side as text, using ε for the empty production."""
    return " ".join(right_side) if right_side else "ε"


def format_production(left_side: str, right_side: RightSide) -> str:
    """Render one production, for example 'S -> a S b'."""
    return f"{left_side} -> {format_right_side(right_side)}"


def grammar_to_text(grammar: Grammar) -> str:
    """Render a whole grammar, one variable per line, alternatives joined by '|'."""
    return "\n".join(
        f"{left_side} -> " + " | ".join(format_right_side(rhs) for rhs in alternatives)
        for left_side, alternatives in grammar.rules.items()
    )


def tokenize_word(grammar: Grammar, text: str) -> list[str]:
    """
    Split a user-typed input string into terminal tokens.

    * "", "ε" or "epsilon" is the empty word.
    * If every terminal is a single character, "aabb" means a, a, b, b
      (spaces are ignored).
    * Otherwise tokens must be separated by spaces: "id plus id".
    """
    stripped = text.strip()
    if stripped in ("", "ε", "epsilon"):
        return []
    if all(len(terminal) == 1 for terminal in grammar.terminals):
        return list(stripped.replace(" ", ""))
    return stripped.split()


def parse_grammar(text: str) -> Grammar:
    """
    Parse grammar text.

    Supported format:
        S -> a S b | ε
        A -> a | b

    The first left-hand-side variable is treated as the start symbol.
    """
    rules = defaultdict(list)

    # Pre-scan: collect every left-hand side, so that a multi-letter variable
    # such as "Term" written alone is not mistaken for compact notation T e r m.
    defined_variables = {
        line.split("->", 1)[0].strip()
        for line in text.splitlines()
        if "->" in line and not line.strip().startswith("#")
    }

    # Read the grammar one line at a time.
    for line_number, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()

        # Ignore blank lines and comment lines.
        if not line or line.startswith("#"):
            continue

        # Every production must contain an arrow.
        if "->" not in line:
            raise GrammarError(f"Line {line_number}: expected '->'.")

        left_side, right_text = map(str.strip, line.split("->", 1))

        # A variable must start with an uppercase letter.
        if not left_side or not left_side[0].isupper():
            raise GrammarError(
                f"Line {line_number}: the left-hand side must be a variable "
                "starting with an uppercase letter."
            )

        # Split alternatives separated by the vertical bar.
        for alternative in right_text.split("|"):
            alternative = alternative.strip()

            # Empty production representations.
            if alternative in ("", "ε", "epsilon", "EPSILON"):
                right_side = tuple()
            else:
                # Symbols separated by spaces are treated as individual tokens.
                right_side = tuple(alternative.split())

                # Support compact one-character notation such as aSb
                # (but never split a token that is itself a defined variable).
                if len(right_side) == 1 and len(right_side[0]) > 1:
                    compact = right_side[0]
                    if (
                        compact not in defined_variables
                        and compact.isalpha()
                        and any(ch.isupper() for ch in compact)
                    ):
                        right_side = tuple(compact)

            rules[left_side].append(right_side)

    # The grammar must contain at least one production.
    if not rules:
        raise GrammarError("Please enter at least one production.")

    # Every left-hand-side symbol is a variable.
    variables = set(rules.keys())

    # Check that every uppercase symbol used on a right-hand side is defined.
    for alternatives in rules.values():
        for right_side in alternatives:
            for symbol in right_side:
                if symbol[0].isupper() and symbol not in variables:
                    raise GrammarError(
                        f"Undefined variable '{symbol}'. Add a production for it."
                    )

    # Any right-hand-side symbol that is not a variable is a terminal.
    terminals = {
        symbol
        for alternatives in rules.values()
        for right_side in alternatives
        for symbol in right_side
        if symbol not in variables
    }

    # Preserve the order in which productions were entered for the start symbol.
    start_symbol = next(iter(rules))

    return Grammar(
        start=start_symbol,
        variables=variables,
        terminals=terminals,
        rules=dict(rules)
    )
