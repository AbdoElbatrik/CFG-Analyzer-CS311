# ------------------------------------------------------------
# Parsing with pre* (Section 5, "Parsing")
#
# The paper: "Every time a transition is added, annotate it with the
# 'reason' for its addition ... After computing pre*({w}), take the
# transition (q0, S, qn) and repeatedly exploit the new information
# until w is derived."
#
# saturation.py already stores a Reason for every transition. Here we
# follow those reasons recursively to build a parse tree, translate the
# tree back from extended CNF to the user's original grammar, and read
# off a leftmost derivation S ⇒ ... ⇒ w.
#
# Why the recursion terminates: a transition's reason only refers to
# transitions that entered δ' BEFORE it was first queued, so following
# reasons always goes back in time and cannot loop.
# ------------------------------------------------------------

from __future__ import annotations

from dataclasses import dataclass, field

from cfg_analyzer.automaton import Transition, word_automaton
from cfg_analyzer.grammar import Grammar
from cfg_analyzer.saturation import SaturationResult, pre_star


@dataclass
class ParseNode:
    """
    A node of a parse tree.

    symbol    the grammar symbol at this node
    children  sub-trees; an empty list for a leaf. A variable with an empty
              child list that is marked `expanded` derived ε.
    """

    symbol: str
    children: list["ParseNode"] = field(default_factory=list)
    expanded: bool = False

    def yield_symbols(self) -> list[str]:
        """The symbols at the leaves, left to right (the derived string)."""
        if not self.expanded:
            return [self.symbol]
        return [s for child in self.children for s in child.yield_symbols()]


def tree_from_transition(result: SaturationResult, transition: Transition) -> ParseNode:
    """
    Build the parse tree that justifies `transition` (q, X, q'): a tree with
    root X whose yield is the label sequence of a path q --> q' in the INPUT
    automaton. The tree uses the grammar given to saturate() (extended CNF).
    """
    reason = result.reasons[transition]
    symbol = transition[1]

    if reason.kind == "initial":
        # A transition of the input automaton: a leaf.
        return ParseNode(symbol)
    if reason.kind == "terminal":
        # A -> a: one terminal child.
        return ParseNode(symbol, [ParseNode(reason.premises[0][1])], expanded=True)
    if reason.kind == "epsilon":
        # A -> ε: no children.
        return ParseNode(symbol, [], expanded=True)
    # 'unit' (one premise) or 'binary' (two premises): recurse into each.
    children = [tree_from_transition(result, premise) for premise in reason.premises]
    return ParseNode(symbol, children, expanded=True)


def remove_helpers(node: ParseNode, helpers: set[str]) -> ParseNode:
    """
    Translate a parse tree over the extended-CNF grammar back to the original
    grammar: every helper variable introduced by cnf.py (T_a or A_1, A_2, ...)
    is replaced by its children. This undoes terminal lifting and binarisation.
    """
    if not node.expanded:
        return ParseNode(node.symbol)

    new_children: list[ParseNode] = []
    for child in node.children:
        cleaned = remove_helpers(child, helpers)
        if cleaned.symbol in helpers and cleaned.expanded:
            new_children.extend(cleaned.children)   # splice the helper away
        else:
            new_children.append(cleaned)
    return ParseNode(node.symbol, new_children, expanded=True)


def leftmost_derivation(root: ParseNode) -> list[list[str]]:
    """
    Read a leftmost derivation off a parse tree: start with the root, and
    repeatedly replace the leftmost not-yet-expanded inner node by its children.
    Returns the list of sentential forms (each a list of symbols).
    """
    form: list[ParseNode] = [root]
    forms = [[root.symbol]]
    while True:
        index = next((i for i, n in enumerate(form) if n.expanded), None)
        if index is None:
            return forms
        form = form[:index] + form[index].children + form[index + 1:]
        forms.append([n.symbol for n in form])


def tree_to_text(node: ParseNode, prefix: str = "", is_last: bool = True, is_root: bool = True) -> str:
    """Draw the tree with box characters, one node per line."""
    label = node.symbol
    if node.expanded and not node.children:
        label += "  →  ε"
    if is_root:
        lines = [label]
        child_prefix = ""
    else:
        lines = [prefix + ("└── " if is_last else "├── ") + label]
        child_prefix = prefix + ("    " if is_last else "│   ")
    for i, child in enumerate(node.children):
        lines.append(tree_to_text(child, child_prefix, i == len(node.children) - 1, False))
    return "\n".join(lines)


def tree_to_dot(root: ParseNode) -> str:
    """Graphviz DOT text for a parse tree (top-down)."""
    lines = ["digraph tree {", '  node [shape=plaintext, fontname="Helvetica"];']
    counter = [0]

    def visit(node: ParseNode) -> str:
        counter[0] += 1
        name = f"n{counter[0]}"
        label = node.symbol.replace('"', '\\"')
        lines.append(f'  {name} [label="{label}"];')
        if node.expanded and not node.children:
            counter[0] += 1
            eps = f"n{counter[0]}"
            lines.append(f'  {eps} [label="ε", fontcolor="gray40"];')
            lines.append(f"  {name} -> {eps};")
        for child in node.children:
            lines.append(f"  {name} -> {visit(child)};")
        return name

    visit(root)
    lines.append("}")
    return "\n".join(lines)


@dataclass
class ParseResult:
    """Result of parsing a word with pre*."""

    accepted: bool
    tree: ParseNode | None                  # parse tree in the ORIGINAL grammar
    derivation: list[list[str]]             # leftmost derivation, empty if rejected
    saturation: SaturationResult


def parse_with_pre_star(grammar: Grammar, tokens: list[str]) -> ParseResult:
    """
    Decide w ∈ L(G) with pre*({w}) and, if accepted, return a parse tree and
    a leftmost derivation S ⇒* w in the user's original grammar.
    """
    automaton = word_automaton(tokens)
    result = pre_star(grammar, automaton)
    final_state = automaton.states[-1]
    root_transition = (automaton.start, grammar.start, final_state)

    if root_transition not in result.saturated.transitions:
        return ParseResult(False, None, [], result)

    cnf_tree = tree_from_transition(result, root_transition)
    tree = remove_helpers(cnf_tree, result.conversion.helpers)
    return ParseResult(True, tree, leftmost_derivation(tree), result)
