---
name: paper-orchestra
description: How to plan, write, revise and review a research paper in this repository. Use it before any work on a paper's text, outline, abstract, introduction, related work, citations, tables, figures or captions, and for a strict review of a draft. Not for code, experiments or project documents.
---

# Writing a paper in this repository

The steps and checks are adapted from [PaperOrchestra](https://github.com/google-research/paper-orchestra/tree/93a0d18f4d099aacf786c329e274f2c50777243f) by Google, commit `93a0d18`, under the [Apache License 2.0](LICENSE). **We changed them:** they are rewritten for this project, and [some rules are replaced](#rules-that-we-replaced). The original is a program. We do not use it, because it sends the whole draft to paid models. Do not install or run it unless the user says so.

If this page and [AGENTS.md](../../../AGENTS.md), a frozen protocol or the user disagree, this page loses.

## Before you start

1. **May the text change now?** Read the newest entries of the [research log](../../../docs/research-log.md). If the user or the team has put the paper on hold, plan or review only, and change no file of the paper.
2. **Find the paper.** It is in `paper/` if the branch has that folder, otherwise in `paper_prewrite/`. Read its README.
3. **Know which file answers what.** Never use a number, a result or a citation from memory or from the chat.

| Question | Source |
| --- | --- |
| What is the idea, and what is proven? | The plan, the protocols and the proofs in `docs/`. Say which proofs a person has checked |
| What was measured? | The reports in `runs/`. If a script writes the paper's numbers, use its macros and never type a number |
| What may be cited? | The paper's `references.bib`, after the [check of each source](references/related-work.md#check-every-source) |
| What does the venue want? | Its official call, opened on the day. Not a community list, and not last year's call |

## The steps

Do only the steps that the task needs, in this order. Show the user the outline before you write whole sections.

1. **Outline.** One claim for the paper, then for every section the question it answers, its evidence and its sources. Format: [outline.md](references/outline.md).
2. **Figures and tables.** Decide them before the text. Each one answers one question of the reader. Rules: [outline.md](references/outline.md#figures-and-tables).
3. **Related work and introduction.** Search, check, group, compare: [related-work.md](references/related-work.md).
4. **The other sections.** See [below](#writing-a-section).
5. **Review and revise,** in rounds: [review.md](references/review.md).
6. **Layout.** Look at the built PDF, page by page: [review.md](references/review.md#layout). If LaTeX is missing, say that nobody has seen the PDF.
7. **Finish.** Run the tests. Write into the research log what you wrote or changed, with the tool and the date. Venues ask how AI was used, and the log is our record. Tell the user what a person still has to check.

## Writing a section

- **Start from the outline.** Every paragraph has one point, and its first sentence says it.
- **Every claim has its evidence next to it:** a number with its denominator, a figure, a proof or a source. If there is none, weaken the claim or cut it.
- **Describe what is there.** Look at a figure before you describe it. Say what works, what does not, and why, but mark a guess about the reason as a guess.
- **Keep kinds of evidence apart:** scripted, recorded and live runs, planned and later analyses, ours and other people's data.
- **Use mathematics only where the proof or the definition needs it.** Define every symbol once.
- **Name limits where they matter,** not only at the end.
- **Do not touch finished sections** while writing a new one, except to keep terms and numbers equal. Then say so.
- **Keep it anonymous** if the venue reviews without names: no authors, no institute, no link to a repository with names.
- **Leave the preamble and the packages alone** unless the build needs a change. Check that every `\begin` has its `\end`, and every `\cite` and `\ref` its target.

The [writing guide](../../../docs/research-writing-guide.md) says more about style and attribution. The [paper checklist](../../../docs/research-paper-checklist.md) says what a finished paper needs.

## Rules that we replaced

Follow the right column, also if you open the original.

| The original | Here | Why |
| --- | --- | --- |
| Never state a limitation in a revision | **State them.** A review may add some | Hiding a known limit misleads the reader |
| Ignore a reviewer's wish for new experiments | **Write it down for the team,** with what it would cost | The wish is often right |
| Cite at least 90% of the papers found | **No quota.** Cite what a sentence needs | Quotas lead to citations that nobody has read |
| Write about a paper from its abstract | **Read the part that you write about** | Abstracts often leave out the limits |
| Always give ablation studies | **Only analyses that were run** | Otherwise somebody invents them |
| Keep a revision if the AI reviewer's score rises | **Keep it if the objection is answered** and nothing true was lost | A model that scores its own text can be pleased without the text getting better |
| Let an image model draw figures | **Draw them with a script or in LaTeX** | We must be able to trace every line, and the venue may restrict generated images |
| Send the draft to other services | **Keep it here** | It is unpublished |

## Done when

- [ ] Every number leads to a file, and every citation to a source that somebody opened.
- [ ] The abstract promises nothing that the results do not show.
- [ ] The closest work gets a fair sentence, also about what it does better.
- [ ] Open objections are listed, not hidden.
- [ ] The tests pass, and the log says what AI did.
