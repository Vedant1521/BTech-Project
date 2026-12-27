# Outline, figures and tables

Adapted and changed from the outline and plotting steps of PaperOrchestra ([source and licence](../SKILL.md)).

## Before the outline

Read all inputs together: the plan, the protocols, the results and the venue's call. A claim that only one of them supports is not ready.

Write down in one sentence each:

1. **The problem,** and who has it.
2. **The gap.** Only as wide as our own data. Two benchmarks are not "agents in general".
3. **The claim,** so that it could turn out false.
4. **The strongest objection,** and what we answer.

## Format

One block per section. Keep it in the chat or in a dated note, not in the paper.

```text
Section:    4.2 How often does order matter?
Answers:    RQ1
Says:       <the finding in one sentence, or "open" if the run is not done>
Evidence:   runs/<report>.json, field <name>. Denominator: <all pairs of tasks>
Shown as:   Table 2
Cites:      <key, and what for>. Every data set, tool, model and method that we use
Limit:      <what this does not show>
Length:     <share of the page limit>
```

- **Name the source, not the topic.** Not "describe the method", but "define the error as in <file>, <section>".
- **A subsection never stands alone.** If there is a 3.1, there is a 3.2. Otherwise leave out the level.
- **Introduction and related work have different jobs.** The introduction says why the problem matters and what we add. Related work compares us with the closest methods. Do not cite the same list twice.
- **Mark what is missing.** A section without a result stays "open". Do not write text around a hoped-for number.

## Figures and tables

Plan them as a list: name, question, kind, source file, script.

- **One question each.** If a sentence answers it, it needs no figure.
- **Numbers come from the script** that reads the report. Nobody copies them by hand.
- **Check each one against its data:** all values right, none left out, axes start where the reader expects, units and denominators there.
- **Check that it can be read:** labels do not overlap, the text is as large as the caption, and it still works in grey.
- **The caption says what to see** and how many cases there are. It does not belong inside the picture.
- **A diagram shows only what the method does.** Check an example in it by running it.
- **Place it** near its first mention and before the conclusion. The text mentions every figure and table.
