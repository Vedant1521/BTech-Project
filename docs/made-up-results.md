# Made-up results: what would count as a failure? (step 4.16)

> **Every number in the tables on this page is invented.** The study has not begun, and no model was asked. Do not quote or copy these numbers. In the text, a real number has a link to its record next to it. All others are invented as well.

**31 December 2026 · by Claude Code (Claude Opus 5.6), for the team.** You need this page between 14 and 16 January, for about 45 minutes. Decide what the paper may say after each outcome, and which outcome is a failure. Do it before the rules are frozen, because once there are results, it is tempting to call any of them a success.

1. Read the [seven outcomes](#the-seven-outcomes) and look at the [tables](#the-tables).
2. Fill in the "Team" columns [here](#what-the-paper-could-say) and [here](#six-questions). My proposals are only proposals.
3. Claude Code then writes your answers into the [rules](order-study-rules-draft.md), before the freeze on 17 January.

## The seven outcomes

| Outcome | What we assumed |
| --- | --- |
| **A. All goes well** | Agents seldom do damage after they are told something new. The forecast is right, and the checks repair most of the errors that they notice |
| **B. Many errors after news** | As A, but three of ten agents go on and do damage although a tool showed them the change |
| **C. Right on average, but not about single pairs** | As A, but every pair goes wrong equally often. So the forecast does not know *which* pairs are dangerous |
| **D. Few pairs, so we cannot tell** | Only ten risky pairs, and single pairs are off by about 12 points |
| **E. The forecast is wrong** | Agents that overlap go wrong 18 points more often than foretold |
| **F. The checks do as much harm as good** | They repair fewer errors and cause new ones. The forecast is a little too low |
| **G. Hardly any risk** | Only six risky pairs, and no damage at all after news |

## The tables

These are the tables that the paper would have, with one row for each invented study instead of each model. How to read them:

- **100,000 runs** means runs of any two tasks of the benchmark at the same time. Most of them never touch the same record, so the numbers are small.
- **News:** a tool tells an agent something else than when it worked alone. **Damage:** wrong final records that no turn leaves.
- **An interval** says which values would still fit. If it is wide, we know little.

<!-- invented: L1 -->
**L1. How often do overlapping agents do damage?** Runs in 100,000, over all pairs of tasks that the model does alone. In brackets: 95% interval.

| Invented outcome | Pairs | Damage | Of it after news | Damage in the runs that went on after news | Without double bookings | All errors | Also counting agents that fail alone | Every kind of pair counts the same |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A. All goes well | 116,403 | 15.4 (8.9 to 26.4) | 11.0 | 20 of 1,000 | 13.9 | 18.6 | 7.5 | 18.5 |
| B. Many errors after news | 116,403 | 168.8 (93.0 to 306.6) | 164.4 | 300 of 1,000 | 152.0 | 210.4 | 82.7 | 169.5 |
| C. Right on average, but not about single pairs | 116,403 | 15.4 (8.0 to 29.4) | 11.0 | 20 of 1,000 | 13.5 | 18.6 | 7.5 | 18.1 |
| D. Few pairs, so we cannot tell | 116,403 | 14.2 (7.6 to 26.6) | 11.0 | 20 of 1,000 | 12.6 | 17.3 | 7.0 | 16.5 |
| E. The forecast is wrong | 116,403 | 15.4 (9.0 to 26.3) | 11.0 | 20 of 1,000 | 13.5 | 18.6 | 7.5 | 18.3 |
| F. The checks do as much harm as good | 116,403 | 15.4 (8.8 to 26.8) | 11.0 | 20 of 1,000 | 13.3 | 18.6 | 7.5 | 18.2 |
| G. Hardly any risk | 116,403 | 2.3 (0.5 to 10.8) | 0.0 | 0 of 1,000 (below 0.3%) | 1.9 | 2.5 | 1.1 | 4.2 |
<!-- end -->

**Look at** B: nearly all of its damage comes after news, so runs alone would have shown only a small part. And in G nothing went wrong after news, but the interval still reaches far up. Six pairs carry all the errors, and 1,000 runs cannot show that damage after news never happens.

<!-- invented: L2 -->
**L2. Is the forecast right?** Only the pairs with the highest forecast. Differences in points, with 95% intervals.

| Invented outcome | Sample | Went wrong | Foretold | Difference | The same without double bookings | The forecast is | Compared with one guess for all pairs (Brier score) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A. All goes well | 20 pairs, 1,000 runs | 29.5% | 28.5% | +1.0 (−1.2 to +3.2) | +0.6 (−1.5 to +2.7) | right | better (+0.018, +0.008 to +0.029) |
| B. Many errors after news | 20 pairs, 1,000 runs | 29.5% | 28.5% | +1.0 (−1.2 to +3.2) | +0.6 (−1.5 to +2.7) | right | better (+0.018, +0.008 to +0.029) |
| C. Right on average, but not about single pairs | 20 pairs, 1,000 runs | 28.0% | 28.5% | −0.5 (−8.1 to +7.1) | −0.9 (−8.1 to +6.3) | right | worse (−0.025, −0.037 to −0.012) |
| D. Few pairs, so we cannot tell | 10 pairs, 1,000 runs | 45.9% | 41.9% | +4.0 (−4.5 to +12.5) | +2.4 (−5.6 to +10.4) | cannot tell | cannot tell (+0.001, −0.015 to +0.018) |
| E. The forecast is wrong | 20 pairs, 1,000 runs | 46.5% | 28.5% | +18.0 (+14.1 to +21.9) | +14.8 (+10.0 to +19.6) | wrong | cannot tell (+0.013, −0.018 to +0.044) |
| F. The checks do as much harm as good | 20 pairs, 1,000 runs | 34.2% | 28.5% | +5.7 (+1.7 to +9.7) | +4.3 (+0.4 to +8.2) | right, but not together with the other test | cannot tell (+0.012, −0.003 to +0.028) |
| G. Hardly any risk | not passed: only 6 pairs, and 8 are needed | – | – | – | – | not tested | – |
<!-- end -->

**Look at** C: the forecast counts as "right", and only the last column shows that it knows nothing about single pairs. And in F, agents go wrong in 34% of the runs instead of the foretold 29%. By our limit of ±10 points this can still be "right". Would a tester mind?

<!-- invented: L3 -->
**L3. Do the two write checks help?** Runs in 100,000, over the same pairs as in L1.

| Invented outcome | Damage without checks | Damage with checks | Difference | The checks | Difference if any one template is left out | Damage only because of the checks | Refused needlessly | Replies more in a refused run |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A. All goes well | 15.4 | 11.5 | −3.8 (−6.8 to −1.0) | they help | −4.5 to −2.8 | 0.9 | 107.4 | +2.5 |
| B. Many errors after news | 168.8 | 149.7 | −19.2 (−26.1 to −13.3) | they help | −20.0 to −17.6 | 0.9 | 64.1 | +2.5 |
| C. Right on average, but not about single pairs | 15.4 | 11.5 | −3.8 (−6.8 to −1.0) | they help | −4.5 to −2.8 | 0.9 | 107.4 | +2.5 |
| D. Few pairs, so we cannot tell | 14.2 | 11.3 | −2.9 (−5.8 to −0.1) | they help, but not together with the other test | −3.5 to −2.2 | 0.9 | 107.3 | +2.5 |
| E. The forecast is wrong | 15.4 | 11.5 | −3.8 (−6.8 to −1.0) | they help | −4.5 to −3.3 | 0.9 | 107.4 | +2.5 |
| F. The checks do as much harm as good | 15.4 | 15.3 | −0.1 (−3.7 to +4.0) | cannot tell | −1.2 to +0.5 | 3.9 | 107.4 | +2.5 |
| G. Hardly any risk | 2.3 | 1.3 | −0.9 (−3.1 to +1.7) | cannot tell | −1.5 to −0.3 | 0.9 | 118.2 | +2.5 |
<!-- end -->

**Look at** the last columns: in A the checks prevent about 4 damaged runs in 100,000 and refuse a call needlessly in more than 100.

<!-- invented: beside -->
**Next to L2. What does the forecast miss, and is the overlap to blame?** The first three columns are about pairs without a foretold error, the last three about the pairs of L2. They count every wrong end, also if an agent fails alone.

| Invented outcome | Errors in pairs without risk | Their chance of an error | Pairs with an error, with and without a shared record | Wrong in turn | Wrong when overlapping | More by the overlap, in points |
| --- | --- | --- | --- | --- | --- | --- |
| A. All goes well | 0 of 200 | below 1.5% | 0 of 20 and 0 of 20 | 12.5% | 33.5% | +21.0 (+9.8 to +32.2) |
| B. Many errors after news | 4 of 200 | below 4.5% | 4 of 20 and 0 of 20 | 12.5% | 33.5% | +21.0 (+9.8 to +32.2) |
| C. Right on average, but not about single pairs | 0 of 200 | below 1.5% | 0 of 20 and 0 of 20 | 12.5% | 32.0% | +19.5 (+10.9 to +28.1) |
| D. Few pairs, so we cannot tell | 0 of 200 | below 1.5% | 0 of 20 and 0 of 20 | 10.0% | 50.9% | +40.9 (+29.1 to +52.7) |
| E. The forecast is wrong | 9 of 200 | below 7.7% | 9 of 20 and 0 of 20 | 12.5% | 50.5% | +38.0 (+27.1 to +48.9) |
| F. The checks do as much harm as good | 0 of 200 | below 1.5% | 0 of 20 and 0 of 20 | 12.5% | 38.2% | +25.7 (+14.9 to +36.5) |
| G. Hardly any risk | – | – | – | – | – | – |
<!-- end -->

**Look at** "Wrong in turn": agents also fail when they do not overlap. Only the last column is the overlap's fault.

<!-- invented: filter -->
**Next to L2. Does the forecast beat a simple filter?** Errors in 100 test runs. The filter keeps every pair in which one agent changes a record that the other one touches. It needs no theory.

| Invented outcome | Pairs chosen by the forecast | Pairs chosen by the filter | The forecast finds more | The forecast is | Pairs of the filter with a foretold error |
| --- | --- | --- | --- | --- | --- |
| A. All goes well | 29.5 | 1.3 | +28.2 (+21.6 to +34.8) | ahead | 4.3% |
| B. Many errors after news | 29.5 | 5.1 | +24.4 (+17.0 to +31.8) | ahead | 4.3% |
| C. Right on average, but not about single pairs | 28.0 | 1.2 | +26.8 (+26.8 to +26.8) | ahead | 4.3% |
| D. Few pairs, so we cannot tell | 45.9 | 1.0 | +44.9 (+36.1 to +53.7) | ahead | 2.2% |
| E. The forecast is wrong | 46.5 | 10.6 | +35.9 (+28.3 to +43.6) | ahead | 4.3% |
| F. The checks do as much harm as good | 34.2 | 1.5 | +32.7 (+26.4 to +39.1) | ahead | 4.3% |
| G. Hardly any risk | – | – | – | – | – |
<!-- end -->

**Look at** E: even a wrong forecast beats the filter by far. So this table cannot say that the forecast is right, only that it saves test runs.

<!-- invented: otherwise -->
**The same, counted in other ways.** The first and the sixth column are runs in 100,000, the others points. L1 and L2 without double bookings stand in their own tables.

| Invented outcome | L1: errors without news, with own times / general times / random starts | L2: difference if both agents do their task alone | L2: only pairs of the live trial | L2: only other pairs | L2: compared with general times (Brier score) | L3: difference without double bookings | Turns: more by the overlap, without double bookings |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A. All goes well | 4.9 / 2.4 / 1.2 | +1.1 (−1.3 to +3.4) | +3.7 (+1.7 to +5.7) | −4.0 (−6.1 to −1.9) | better (+0.026, +0.015 to +0.037) | −3.6 (−6.2 to −1.4) | +24.3 (+16.0 to +32.6) |
| B. Many errors after news | 4.9 / 2.4 / 1.2 | +1.1 (−1.3 to +3.4) | +3.7 (+1.7 to +5.7) | −4.0 (−6.1 to −1.9) | better (+0.026, +0.015 to +0.037) | −17.8 (−24.5 to −12.4) | +24.3 (+16.0 to +32.6) |
| C. Right on average, but not about single pairs | 4.9 / 2.4 / 1.2 | −0.5 (−8.5 to +7.4) | +0.5 (−8.9 to +9.9) | −2.3 (−19.3 to +14.7) | cannot tell (0.000, −0.017 to +0.017) | −3.6 (−6.2 to −1.4) | +22.8 (+18.0 to +27.6) |
| D. Few pairs, so we cannot tell | 3.6 / 1.8 / 0.9 | +4.2 (−4.7 to +13.2) | +11.5 (+3.3 to +19.7) | −7.2 (−17.6 to +3.1) | better (+0.059, +0.024 to +0.094) | −2.7 (−5.3 to −0.5) | +40.1 (+27.0 to +53.2) |
| E. The forecast is wrong | 4.9 / 2.4 / 1.2 | +18.9 (+14.9 to +23.0) | +22.6 (+19.2 to +26.1) | +9.4 (+5.3 to +13.5) | better (+0.072, +0.050 to +0.094) | −3.6 (−6.2 to −1.4) | +38.5 (+28.3 to +48.7) |
| F. The checks do as much harm as good | 4.9 / 2.4 / 1.2 | +6.0 (+1.8 to +10.2) | +10.5 (+7.0 to +13.9) | −3.1 (−7.5 to +1.2) | better (+0.037, +0.022 to +0.051) | +0.1 (−3.1 to +3.9) | +28.0 (+19.4 to +36.6) |
| G. Hardly any risk | 2.5 / 1.3 / 0.6 | – | – | – | – | −1.4 (−3.5 to +0.7) | – |
<!-- end -->

**Look at** the first column: how long agents think decides how often they overlook each other. So L1 holds for the times that we measured, and for no others.

## What the paper could say

| Outcome | The paper could say | A failure? My proposal | Team |
| --- | --- | --- | --- |
| **A** | Overlapping agents rarely do damage. Runs alone tell where, and two simple checks prevent about a quarter of it | No | |
| **B** | Showing the change is not enough. Runs alone give only a lower limit | No. But the title must not promise that runs alone are enough | |
| **C** | Runs alone tell how often it happens, but not in which pairs | **Yes, for the forecast.** A tester needs to know which pairs to test | |
| **D** | We measured how often it happens in this benchmark. We cannot tell whether the forecast is right or the checks help ([question 2](#six-questions)) | **Yes, for both claims.** Only the measurement is left | |
| **E** | The forecast is too low. Our numbers from [recorded runs](recorded-runs.md) then get a warning. They are lower limits only if agents behave alone as they do together, and that is what went wrong here | **Yes, for the forecast.** It is still a result if we find out why | |
| **F** | We cannot tell whether the checks help or do harm. Nothing about the forecast either ([question 2](#six-questions)) | **Yes, for both claims.** Only the measurement is left | |
| **G** | Such errors are very rare in this benchmark. Our 95% interval ends at about one run in 9,000 | **Yes, for the study as planned.** Neither the forecast nor the checks are shown to work | |

## Six questions

| | Question | My proposal | Why | Team |
| --- | --- | --- | --- | --- |
| **1** | The forecast is right on average, but no better than one guess for all pairs (C). May the paper still say that runs alone foretell these errors? | **No.** Then it only says how often they happen, not where | Rule 12 cannot see this. With pairs like those of our live trial, and a forecast that is off by about 10 points for single pairs, it would still beat the guess in 97% of studies with 20 pairs and in 71% with ten ([numbers](../runs/order-study-sizing/one-guess.json)). In the trial itself, its squared error was lower by 0.087 (−0.004 to +0.179), so there we cannot tell | |
| **2** | A test holds alone, but not together with the other one (D and F). Does it count? | **No.** We say "cannot tell" | Rule 14 already says so. It is easy to forget, because the plain interval looks good | |
| **3** | How many errors in pairs without risk are too many? | **One is enough to forbid "finds all errors",** and without any error we do not say it either. We report how many runs and how many pairs go wrong, and how far the forecast is ahead of a [simple filter](order-study-rules-draft.md#added-on-29-december) | Until 31 December I proposed a limit of five in 200 runs. [Codex rejected it](response-to-codex-decisions.md#the-twelve-questions), and rightly so: all five could come from one pair | |
| **4** | How many needless refusals is one prevented error worth? | **No limit,** but both numbers always stand together | In the recorded runs of 24 models, there are 18 needless refusals for each error in which a check refuses a call (median, from 2 to 68, [numbers](../runs/order-study-sizing/check-test.json)). A company with costly errors may accept that, another one may not | |
| **5** | What if the checks do harm? Until 31 December the rules had no word for it | **"They do harm",** if the whole interval lies above 0 | The interval has two sides anyway, so this costs nothing. The program already does it. The team can still object | |
| **6** | When is the paper too weak for ICSE? | **If neither the forecast nor the checks are shown to work** (D, F and G). Then the journal EMSE is the better place | One of the two and a careful measurement can still carry a paper. The [plan](order-study-plan.md#dates) already names EMSE as the way out | |

The size of the limit itself, ±10 points, is a question for the supervisor ([step 4.16](progress-checklist.md#part-4-the-study)).

## What making them up showed

- **Rule 12 has a gap** (question 1). It opens if the forecasts lie close together, as in C, where they go from 6% to 60%. With pairs as different as those of the live trial (0% to 100%), a forecast that knows nothing would end in "cannot tell" in at least 98% of studies ([numbers](../runs/order-study-sizing/one-guess.json)).
- **D is the outcome to prepare for.** With about ten risky pairs we already [expect](order-study-rules-draft.md#analysis) "cannot tell" for the forecast. Then the checks have to pass a stricter level, and in D they just miss it. In our simulation, if two of three refused agents recover, the checks pass the plain level in 83% of studies and the stricter one in 71% ([numbers](../runs/order-study-sizing/check-test.json), median of the recorded models). So few pairs can cost us both claims at once.
- **Even a useful forecast can miss the mark in question 1.** In F it does, although there are 20 pairs and single pairs scatter by only about 9 points. The reason is again that the forecasts lie closer together than in the trial. So "cannot tell" there does not mean that the forecast is useless.
- **All seven outcomes can be told apart.** But A and C both say that the forecast is right. Only the comparisons with other forecasts (Brier score) show the difference, so these columns have to be in the paper.

## How they are made

Only the runs are invented: how many there are and how they end. The study's own program adds them up, works out the intervals and gives the verdicts. The benchmark is invented too, with as many tasks and templates as WorkBench. The rates without news lie near those of our [recorded runs](recorded-runs.md), so the tables have a realistic size.

This prints the tables, and with `--write` it replaces them on this page:

```bash
PYTHONPATH=src .venv/bin/python scripts/made_up_results.py
```

The same tables for a real study, or for a rehearsal, come from the files that its stages leave:

```bash
PYTHONPATH=src .venv/bin/python scripts/result_tables.py runs/order-study/some-study
```

This works out the numbers in question 1:

```bash
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/size_one_guess.py
```
