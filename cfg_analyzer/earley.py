# ------------------------------------------------------------
# Earley membership recognizer
# Checks whether an input string belongs to a CFG language.
#
# This is NOT the paper's algorithm. It is kept as an independent
# membership checker to compare against the pre*-based membership
# test in applications.py (Section 5 of the paper also compares the
# two: both are cubic in general and quadratic for unambiguous grammars).
# ------------------------------------------------------------

from cfg_analyzer.grammar import Grammar


def earley_membership(grammar: Grammar, tokens: list[str]) -> tuple[bool, list[set]]:
    """
    Return (accepted, chart).

    Earley items have the form:
        (left_side, right_side, dot_position, origin_position)

    The algorithm uses:
      1. Prediction: expand a variable expected next.
      2. Scanning: match a terminal against the next input token.
      3. Completion: finish a production and advance its waiting parent.
    """

    variables = grammar.variables
    rules = grammar.rules
    start_symbol = grammar.start

    # Add a new artificial start rule: $START -> original_start.
    augmented_start = "$START"
    all_rules = dict(rules)
    all_rules[augmented_start] = [(start_symbol,)]

    # Create one chart set for each input position.
    chart = [set() for _ in range(len(tokens) + 1)]

    # An item stores: (LHS, RHS, dot, origin).
    # The dot shows how much of the production has been recognized.
    chart[0].add((augmented_start, (start_symbol,), 0, 0))

    # Process every input position from left to right.
    for position in range(len(chart)):
        changed = True

        # Repeat while new items are being added to this chart position.
        # This is important for epsilon and recursive productions.
        while changed:
            changed = False

            for item in list(chart[position]):
                left_side, right_side, dot, origin = item

                # ------------------------------------------------
                # Case 1: The production still has a symbol to read.
                # ------------------------------------------------
                if dot < len(right_side):
                    next_symbol = right_side[dot]

                    # PREDICTION:
                    # If the next symbol is a variable, add all its productions.
                    if next_symbol in variables:
                        for production in rules[next_symbol]:
                            predicted_item = (
                                next_symbol,
                                production,
                                0,
                                position
                            )

                            if predicted_item not in chart[position]:
                                chart[position].add(predicted_item)
                                changed = True

                    # SCANNING:
                    # If the next symbol is a terminal, compare it with the input.
                    elif (
                        position < len(tokens)
                        and tokens[position] == next_symbol
                    ):
                        scanned_item = (
                            left_side,
                            right_side,
                            dot + 1,
                            origin
                        )
                        chart[position + 1].add(scanned_item)

                # ------------------------------------------------
                # Case 2: The production has been fully recognized.
                # Apply COMPLETION to advance items waiting for this variable.
                # ------------------------------------------------
                else:
                    for parent_item in list(chart[origin]):
                        parent_left, parent_right, parent_dot, parent_origin = parent_item

                        # The parent must be waiting for the completed variable.
                        if (
                            parent_dot < len(parent_right)
                            and parent_right[parent_dot] == left_side
                        ):
                            completed_parent = (
                                parent_left,
                                parent_right,
                                parent_dot + 1,
                                parent_origin
                            )

                            if completed_parent not in chart[position]:
                                chart[position].add(completed_parent)
                                changed = True

    # The input is accepted if the augmented start production is complete
    # at the final input position and started at position zero.
    final_item = (augmented_start, (start_symbol,), 1, 0)
    accepted = final_item in chart[len(tokens)]

    return accepted, chart
