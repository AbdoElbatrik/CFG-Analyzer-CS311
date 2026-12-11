# CFG Analyzer & Membership Tester

A Python implementation of the **automaton-saturation (pre\*) framework** for problems on
context-free grammars, with a Streamlit interface that visualises the algorithm step by step.

CS311 — Introduction to Theoretical Computer Science · Individual Final Project, Phase 2.

---

## 1. Research paper

> J. Esparza, P. Rossmanith, and S. Schwoon,
> **“A Uniform Framework for Problems on Context-Free Grammars”**,
> arXiv:2410.19386 [cs.FL], 2024. (The work builds on Bouajjani et al.,
> *Information Processing Letters* 74(5–6):221–227, 2000.)
>
> Link: <https://arxiv.org/abs/2410.19386> · DOI: <https://doi.org/10.48550/arXiv.2410.19386>

## 2. Project objective

Textbooks solve membership, emptiness, finiteness, nullable/useful variables, and so on with a
*different* algorithm each. The paper shows that they can all be solved by **one** procedure:
computing the set of predecessors pre\*(L) of a regular language L by *saturating* a finite
automaton. This project:

1. implements that saturation algorithm (Section 4 of the paper) faithfully;
2. applies it to the problems of Section 5 (membership, parsing, useful variables, emptiness,
   finiteness, nullable variables);
3. checks every answer against independent classical algorithms (Earley, fixed-point analysis);
4. provides an interactive interface to demonstrate and explain all of this.

## 3. Theoretical background

* **Context-free grammar** G = (V, T, P, S). Σ = V ∪ T. αAγ ⇒ αβγ when A → β ∈ P;
  ⇒\* is the reflexive–transitive closure.
* **Predecessors.** For L ⊆ Σ\*: pre\*(L) = { α ∈ Σ\* | α ⇒\* β for some β ∈ L }.
  Strings in L may contain variables as well as terminals.
* **Key theorem (Book & Otto; Büchi; Caucal).** If L is regular then pre\*(L) is regular, and an
  automaton for it can be computed from an automaton for L.
* **Finite automata** A = (Q, Σ, δ, q0, F) without ε-transitions; q —w→ q' means w can be read
  from q to q'.
* **Extended Chomsky normal form.** Every production is A → BC, A → a, A → B or A → ε. Unlike
  textbook CNF, unit and ε-productions are allowed, so any grammar can be converted in linear time.

CS311 topics involved: context-free grammars and derivations, regular languages and finite
automata, closure properties, normal forms, decision problems for CFLs, algorithm complexity.

## 4. The saturation algorithm

**Saturation rule (Section 3).** Start from an automaton for L and repeat until nothing changes:

> If A → β ∈ P and q —β→ q' in the current automaton, add the transition (q, A, q').

No states are added, only variable-labelled transitions, so the procedure terminates (at most
|Q|·|Σ|·|Q| transitions). Lemmas 1 and 2 of the paper prove that the result accepts exactly pre\*(L).

**Efficient worklist algorithm (Section 4)**, implemented in
[cfg_analyzer/saturation.py](cfg_analyzer/saturation.py) → `saturate()`. The code is commented
with the paper's line numbers:

```
 1  δ' ← ∅;  η ← δ
 2  for all A → a ∈ P, (q, a, q') ∈ δ:   η ← η ∪ {(q, A, q')}
 3  for all A → ε ∈ P, q ∈ Q:            η ← η ∪ {(q, A, q)}
 4  while η ≠ ∅:
 5      remove t = (q, B, q') from η
 6      if t ∉ δ':
 7          δ' ← δ' ∪ {t}
 8-9        for all A → B  ∈ P:                       η ← η ∪ {(q, A, q')}
10-12       for all A → BC ∈ P, (q', C, q'') ∈ δ':   η ← η ∪ {(q, A, q'')}
13-15       for all A → CB ∈ P, (q'', C, q) ∈ δ':    η ← η ∪ {(q'', A, q')}
17  return (Q, Σ, δ', q0, F)
```

How the implementation realises it:

| Paper | This project |
|---|---|
| δ' (bit array) | Python `set` of `(q, X, q')` tuples |
| η (stack) | `collections.deque` used as a FIFO queue (any order is correct; FIFO makes traces easier to read) |
| second bit array preventing duplicates in η | `ever_queued` set |
| B_chain, B_front, B_back production indexes | `chain`, `front`, `back` dictionaries, built once |
| Back(q', C) and Front(C, q) sets | `successors[(q', C)]` and `predecessors[(C, q)]` lists, updated at line 7 |
| “annotate each transition with its reason” (Section 5, parsing) | `Reason` objects: production, matched transitions, and paper line |

Any grammar is first converted to extended CNF by
[cfg_analyzer/cnf.py](cfg_analyzer/cnf.py) (terminal lifting `T_a → a`, then binarisation
`A → X1 A_1, A_1 → X2 …`). The wrapper `pre_star(grammar, automaton)` does the conversion and the
saturation together.

`saturate_by_rule()` applies the plain Section 3 rule directly to the original grammar. It is
slow and used only as a reference: the tests check that the efficient algorithm produces the same
transitions on 175 random automata (7 grammars × 25 seeded automata).

### Worked example: Figure 1 of the paper

Grammar `A → a | BB`, `B → AB | b`; automaton for a(ba)\*b. Output of
`python examples/paper_figure1_trace.py` (abridged; full file:
[examples/paper_figure1_trace.txt](examples/paper_figure1_trace.txt)):

```
Lines 1-3 — initial worklist η:
  (q0, a, q1) (q1, b, q2) (q2, a, q1)          line 1
  (q0, A, q1) (q1, B, q2) (q2, A, q1)          line 2  (A -> a, B -> b)
Lines 4-15 — worklist loop:
  Step  5: examine (q1, B, q2)
           + queue (q0, B, q2)  because B -> A B and (q0, A, q1) · (q1, B, q2) (line 15)
  Step  6: examine (q2, A, q1)
           + queue (q2, B, q2)  because B -> A B and (q2, A, q1) · (q1, B, q2) (line 12)
  Step  8: examine (q2, B, q2)
           + queue (q2, A, q2)  because A -> B B and (q2, B, q2) · (q2, B, q2) (line 12)
           + queue (q1, A, q2)  because A -> B B and (q1, B, q2) · (q2, B, q2) (line 15)
           + queue (q0, A, q2)  because A -> B B and (q0, B, q2) · (q2, B, q2) (line 15)
Added transitions: (q0,A,q1) (q0,A,q2) (q0,B,q2) (q1,A,q2) (q1,B,q2) (q2,A,q1) (q2,A,q2) (q2,B,q2)
```

These are exactly the eight transitions listed in Section 3 of the paper; a unit test asserts this.

## 5. Applications supported

| Problem | Regular language L (automaton size) | Question | Function |
|---|---|---|---|
| Membership of w | {w} (n+1 states) | S ∈ pre\*({w}) | `applications.is_member` |
| Parsing | {w} + stored reasons | follow reasons from (q0, S, qn) | `parsing.parse_with_pre_star` |
| Nullable variables | {ε} (1 state) | A ∈ pre\*({ε}) | `applications.nullable_variables` |
| Productive variables | T\* (1 state) | A ∈ pre\*(T\*) | `applications.productive_variables` |
| Emptiness | T\* (1 state) | S ∉ pre\*(T\*) | `applications.is_empty` |
| Reachable variables | Σ\*AΣ\* (2 states, per A) | S ∈ pre\*(Σ\*AΣ\*) | `applications.reachable_variables` |
| Useful variables | T\*AT\* (2 states, per A) + T\* | S ∈ pre\*(T\*AT\*) and A productive | `applications.useful_variables` |
| Finiteness | T⁺AT\* ∪ T\*AT⁺ (4 states, per A) | A ∈ pre\*(…) in the reduced grammar | `applications.analyze_finiteness` |
| Any regular target | user-supplied automaton | S ∈ pre\*(L(A)) | `applications.derives_into_language` |

Notes on the applications that need more than a single saturation:

* **Parsing.** The tree is rebuilt by following the stored reasons from (q0, S, qn). Helper
  variables from the CNF conversion are then spliced out, so the tree and the leftmost derivation
  use the user's original grammar. For an ambiguous grammar, only *one* parse tree is returned.
* **Reachable vs. useful.** The paper's T\*AT\* test asks whether S ⇒\* w1Aw2 with *terminal*
  w1, w2. That is stronger than textbook reachability: for `S → AB, A → a, B → B`, A is reachable
  but fails the T\*AT\* test. Both are implemented. Textbook reachability uses the same two-state
  automaton with loops over all of Σ, and usefulness = T\*AT\* ∩ productive.
* **Finiteness** needs an extra step that is *not* a pre\* computation:
  `reduce_grammar()` deletes productions that mention useless variables. Then one saturation
  is run per remaining variable. For an infinite language a witness derivation A ⇒\* uAv is
  rebuilt from the reasons.

## 6. System architecture

```
                    ┌──────────────┐
  grammar text ───▶ │  grammar.py  │── Grammar ──┐
                    └──────────────┘             ▼
                                         ┌──────────────┐
                                         │    cnf.py    │  extended CNF + helper set
                                         └──────┬───────┘
  automaton text ─▶ ┌──────────────┐            ▼
  or a builder  ──▶ │ automaton.py │──▶ ┌────────────────┐   SaturationResult
                    └──────────────┘    │ saturation.py  │──▶ (A_pre*, reasons,
                                        │   pre_star()   │     steps, counters)
                                        └───────┬────────┘
                         ┌──────────────────────┼─────────────────────┐
                         ▼                      ▼                     ▼
                 ┌─────────────────┐   ┌────────────────┐   ┌──────────────────┐
                 │ applications.py │   │   parsing.py   │   │      app.py      │
                 │ membership,     │   │ tree from      │   │ Streamlit UI and │
                 │ nullable, ...   │   │ reasons,       │   │ Graphviz views   │
                 │ finiteness      │   │ derivation     │   └──────────────────┘
                 └─────────────────┘   └────────────────┘
        independent baselines for comparison:  earley.py   analysis.py
```

## 7. Project structure

```
CFG-Analyzer-Project/
├── app.py                       Streamlit interface (9 tabs)
├── cfg_analyzer/
│   ├── grammar.py               grammar parser, Grammar data class, tokenizer
│   ├── automaton.py             finite automata: parser, acceptance, builders, DOT export
│   ├── cnf.py                   conversion to extended CNF
│   ├── saturation.py            ★ the pre* saturation algorithm (Sections 3–4)
│   ├── applications.py          Section 5 applications built on pre*
│   ├── parsing.py               parse trees / derivations from saturation reasons
│   ├── earley.py                Earley recognizer (baseline for comparison)
│   └── analysis.py              classical fixed-point analysis (baseline for comparison)
├── examples/
│   ├── example_cases.py         13 example cases with hand-derived expected answers
│   ├── run_examples.py          runs them; writes sample_output.txt
│   ├── sample_output.txt        generated output (grammar, automaton, expected, actual)
│   ├── paper_figure1_trace.py   step-by-step trace of Figure 1
│   └── paper_figure1_trace.txt  generated trace
├── tests/
│   ├── test_saturation.py       the algorithm itself (32 tests)
│   ├── test_applications.py     applications + cross-checks (71 tests)
│   ├── test_automaton_cnf.py    automata and CNF conversion (15 tests)
│   └── test_cfg.py              original parser/Earley/analysis tests (8 tests)
├── pytest.ini
├── requirements.txt
└── README.md
```

## 8. Installation

Requirements: Python 3.10 or newer, and pip.

```bash
pip install -r requirements.txt
```

No system Graphviz installation is needed: Streamlit renders the DOT graphs in the browser.

## 9. Running the application

```bash
streamlit run app.py
```

Tabs: **Grammar** (input + extended-CNF view) · **Automaton** (presets or custom target language)
· **Saturation** (before/after graphs, step slider, full trace and justifications) ·
**Membership** (pre\* vs. Earley, CYK-like table) · **Grammar properties** (pre\* vs. classical) ·
**Parsing / derivation** (parse tree + leftmost derivation) · **Finiteness** (reduced grammar,
witness) · **Examples** (expected vs. actual, load into editors) · **Algorithm explanation**.

Suggested demonstration: choose *Paper Figure 1 grammar*, click **Load selected example**, open
**Saturation (pre\*)** and move the step slider from 0 to the end.

### Input formats

Grammar: one variable per line, `|` for alternatives, `ε` or `epsilon` for the empty string,
variables start with an uppercase letter, multi-character symbols separated by spaces. The first
variable is the start symbol.

```text
E -> E plus T | T
T -> id
```

Automaton:

```text
states: q0 q1 q2
start: q0
final: q2
q0 a q1
q1 b q2
q2 a q1
```

Transition labels may be terminals or variables (e.g. to express T\*AT\*).

## 10. Running the tests and examples

```bash
pytest                              # 126 tests
python examples/run_examples.py     # 13 examples, writes examples/sample_output.txt
python examples/paper_figure1_trace.py
```

The tests cover: Figure 1 of the paper (exact expected transitions); each production form and
the paper line that handles it (2, 3, 9, 12, 15); the initial worklist; each transition examined
exactly once; duplicate prevention; fixed point; termination on cyclic grammars; independence of
the processing order; agreement with the Section 3 rule on random automata; membership against
Earley for **every** word up to length 6 over nine grammars (including ambiguous ones); the
substring property (qᵢ, A, qⱼ) ⇔ A ⇒\* wᵢ₊₁…wⱼ; validity of every derivation step in parsing;
nullable/productive/reachable/emptiness against the classical algorithms; finite and infinite
languages; and target automata other than {w}.

## 11. Sample inputs and outputs

From `examples/sample_output.txt` (generated by running the code, not typed by hand):

| # | Grammar | Input / target | Expected | Actual |
|---|---|---|---|---|
| 1 | `A → a \| BB`, `B → AB \| b` | Figure 1 automaton, A ∈ pre\*(L)? | Yes | Yes |
| 2 | `S → aSb \| ε` | `aabb` | Yes | Yes |
| 3 | `S → aSb \| ε` | `aab` | No | No |
| 4 | `S → SS \| a` (ambiguous) | `aaaa` | Yes | Yes |
| 5 | arithmetic E/T/F grammar | `id plus id times id` (parse) | Yes | Yes |
| 6 | `S → AB \| a`, `A → ε \| aA`, `B → A \| b` | nullable | {A, B, S} | {A, B, S} |
| 7 | `S → A \| B`, `A → aA`, `B → b` | productive | {B, S} | {B, S} |
| 8 | `S → aS \| A`, `A → Ab` | productive (empty language) | ∅ | ∅ |
| 9 | `S → aA`, `A → b`, `B → A` | reachable | {A, S} | {A, S} |
| 10 | `S → AB \| a`, `A → a`, `B → Bb` | useful | {S} | {S} |
| 11 | `S → aA \| bA`, `A → a \| b` | finiteness | finite | finite |
| 12 | `S → aSb \| ε` | finiteness | infinite | infinite |
| 13 | `S → aSb \| ε` | target b a\*, S ∈ pre\*(L)? | No | No |

Parsing example 5 produces the leftmost derivation
`E ⇒ E plus T ⇒ T plus T ⇒ F plus T ⇒ id plus T ⇒ id plus T times F ⇒ … ⇒ id plus id times id`.

## 12. Complexity (as stated in the paper)

With p the size of the productions and s the number of automaton states, the paper proves:

* **O(p·s³) time and O(p·s²) space** for the Section 4 algorithm (earlier versions: O(p·s⁴) time;
  O(p·s³) time and space in [Bouajjani et al.]). Time is dominated by lines 12 and 15, executed at
  most once per production A → BC and states q, q', q''.
* **O(p·s²) time for unambiguous grammars** (q'' is then determined by q and q').
* Membership: s = n + 1, giving O(n³) time / O(n²) space for a fixed grammar, like CYK, and
  quadratic for unambiguous grammars, like Earley.
* Productive / nullable / emptiness: one state, O(p). Useful variables: O(p·|V|), worse than
  the textbook O(p) for reachability. Finiteness: quadratic time, linear space in the grammar size.

**What this implementation does and does not show.** The code uses the data structures behind
these bounds: production indexes, Back/Front sets, a duplicate-free worklist, and each transition
examined once. The interface also reports *measured* counters, for example the number of
executions of lines 12/15. However, Python sets and dictionaries give *expected* (not worst-case)
constant-time operations, unlike the paper's bit arrays. The cost of building the trace for the
interface is also extra. **No benchmark has been run, and no claim is made that this
implementation achieves the paper's bounds in practice.**

## 13. Differences between the paper and this implementation

| Aspect | Paper | This project |
|---|---|---|
| Grammar form | assumes extended CNF given | converts any grammar automatically (`cnf.py`) and translates results back |
| Worklist η | stack | FIFO queue (order-independent result; tested) |
| δ' and duplicate check | bit arrays | Python sets |
| Line 6 check | needed | kept for fidelity, but always true because duplicates are never queued |
| Parsing | sketched in one paragraph | implemented; returns one parse tree for ambiguous grammars |
| Reachability | T\*AT\* test | both T\*AT\* (paper) and Σ\*AΣ\* (textbook) |
| Finiteness | “first rid G of useless symbols” | `reduce_grammar()` as an explicit separate step, plus a witness derivation |
| Assumption “every symbol of Σ occurs in a production” | assumed | not needed; unused symbols simply produce no transitions |

## 14. Limitations and what is not implemented

* **Containment L(G) ⊆ L** (mentioned in Section 5 via the complement automaton) is *not*
  implemented, because it needs automaton complementation and determinisation, which this project
  does not provide. The related question L(G) ∩ L ≠ ∅ *is* supported
  (`derives_into_language`).
* Parsing returns one derivation; it does not enumerate all parse trees or count ambiguity.
* Performance is suitable for teaching-sized inputs (the interface re-runs everything on each
  interaction). It has not been optimised or benchmarked.
* Automata have no ε-transitions, as in the paper's definition.
* Grammar input: variables must start with an uppercase letter; compact notation such as `aSb` is
  split into single characters unless the token is itself a defined variable.
* The Earley recognizer and the classical fixed-point analysis are **not** the paper's method.
  They are kept only as independent baselines to cross-check the pre\* results.

## 15. References

1. J. Esparza, P. Rossmanith, S. Schwoon. *A Uniform Framework for Problems on Context-Free
   Grammars.* arXiv:2410.19386, 2024. <https://arxiv.org/abs/2410.19386>
2. A. Bouajjani, J. Esparza, A. Finkel, O. Maler, P. Rossmanith, B. Willems, P. Wolper. *An
   efficient automata approach to some problems on context-free grammars.* Information Processing
   Letters 74(5–6):221–227, 2000.
3. R. V. Book, F. Otto. *String-Rewriting Systems.* Springer, 1993.
4. J. E. Hopcroft, J. D. Ullman. *Introduction to Automata Theory, Languages and Computation.*
   Addison-Wesley, 1979.
5. J. Earley. *An efficient context-free parsing algorithm.* Communications of the ACM
   13(2):94–102, 1970.
