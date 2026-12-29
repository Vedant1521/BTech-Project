# The paper (first draft, December 2026)

*Silent but Foreseeable: Overlap Errors of LLM Agents Worked Out from Runs Recorded Alone.* The title is a working title.

**The team chose this as its main paper on 29 December 2026** ([decisions](../docs/team-decisions.md)). The text below is still the draft from before, so its structure and some claims will change (step 5.4 of the [checklist](../docs/progress-checklist.md#part-5-paper-and-submission)). It puts the public recorded runs and the theory in the centre, and uses the live pilots to check the forecasts.

| File | What is in it |
| --- | --- |
| [main.tex](main.tex) | The frame. The text is in [sections](sections) |
| [references.bib](references.bib) | 58 sources. The data come from arXiv and Crossref, not from memory |
| [reviews](reviews) | Our own strict reviews of this draft. [Round 1](reviews/round-1.md) says what was wrong, what is fixed and what still has to wait |
| [generated](generated) | Numbers, tables and the figure, written by a script. **Do not edit** |
| [generated/numbers.md](generated/numbers.md) | Where each number comes from |

## Build it

LaTeX is not installed on the Mac where this was written, so **nobody has built the PDF yet.** A test checks what can be checked without LaTeX: citations, references, macros, brackets and environments. To build it, upload this folder to Overleaf, or run:

```bash
cd paper && latexmk -pdf main.tex
```

## Numbers

Nobody types a measured number into the text. It uses macros such as `\WBMeet`. To update them after a new run:

```bash
.venv/bin/python scripts/make_paper.py
```

The tests fail if a report has changed and this was forgotten. These numbers are typed by hand, because no report holds them:

| Number | Where in the paper | Source |
| --- | --- | --- |
| 28 and 18 of 28 tasks, 8 + 6 + 4 pairs, three reply sets | Study design | [Live pilot](../docs/live-pilot-protocol.md) |
| 81 different conversations | Threats | [Live checks](../docs/live-checks-protocol.md#what-this-does-not-show) |
| 18 of 1,194 false errors | Threats | [Recorded runs](../docs/recorded-runs.md#deviations) |
| 46 pairs read by hand: 8, 8 and 30 | Results, RQ1 | [Recorded runs](../docs/recorded-runs.md#read-by-hand). Claude Code read them. A person has to repeat it |
| 2 s, 10 s and 0.05 s | Method | [size_order_study.py](../scripts/size_order_study.py) |
| At most five meetings | Results, RQ5 | [Live pilot](../docs/live-pilot-protocol.md#result) |
| Nearly a third, 15 groups. 62%, ten groups | Related work | [TMerge](https://arxiv.org/abs/2612.14219), section 2.2 and figure 2 |

## Before it can be submitted

- [ ] The team decides on the paper, the title, the authors and their order (4.11, 5.10).
- [ ] A person checks the proofs (5.3) and repeats what was read by hand (4.6, 4.35).
- [ ] Two strict reviews of this draft, with everything fixed that they say must be fixed (5.13). [Round 1](reviews/round-1.md) is done: 23 of 32 points are fixed. Round 2 comes before the submission.
- [ ] The main live study, or a reason why the pilots are enough (4.18 to 4.29).
- [ ] A person reads the closest papers in full (5.1). Search for new ones again (4.20).
- [ ] The official template, page limit and rules on AI use (5.8).
- [ ] The package with code and data, and a licence (5.6).
- [ ] Go through the [paper checklist](../docs/research-paper-checklist.md).

The assumption that the paper calls A6 is A7 in [order-theory.md](../docs/order-theory.md). The paper does not need the A6 of that page.

The draft of the first version is in [paper_prewrite](../paper_prewrite).
