# Strict review of our draft, round 1 (step 5.13)

**27 December 2026.** Claude Code read the draft of commit `a5452a3` twice, as a strict reviewer of ICSE would: first for the methods and claims, then for the framing, related work and presentation. Claude Code also wrote the draft, so it is not independent. **This does not replace a human reader.** The second round comes before the submission.

The criteria and outcomes are those of the [ICSE 2027 call](https://conf.researchr.org/track/icse-2027/icse-2027-research-track). The call for 2028 is not out yet.

## In short

- **Verdict on the draft as it was: reject.** The idea is new and the data are open, but several sentences claimed more than the data show, and one important assumption had not been tested.
- **23 of 32 points are fixed.** Three claims are weaker now: better models, recovery after a refusal, and what "silent" means. No measured number of the study was wrong, but the way we compared requests was unfair, and "50 models" counted some models twice.
- **Verdict on the draft as it is now: major revision at best.** What is missing most is a live study in which agents really act at the same time. Then come proofs and readings that a person has checked, and a length that fits.

| Criterion (1 = poor, 5 = excellent) | Before | Now | What would raise it |
| --- | --- | --- | --- |
| Novelty | 3 | 3 | Agents that really overlap (4.39, main study). The proofs of the main theorems are short, so the evidence has to carry the paper |
| Rigor | 2 | 3 | The main live study, checked proofs, a second reader |
| Relevance | 3 | 3 | Showing that the problem occurs in tasks outside benchmarks |
| Verifiability and transparency | 4 | 4 | An anonymous package that a stranger has run |
| Presentation | 2 | 3 | One main story, 10 pages, a PDF that somebody has looked at |

## First reading: methods and claims

### Fixed

| | What was wrong | What we did |
| --- | --- | --- |
| M1 | **The most important number was hidden.** The abstract said that order can matter in 1.6% of the pairs and that all models have pairs at risk. It did not say that only 0.03% of the pairs are at risk. The paper asks "how often?" and never gave the answer for a random pair | Both numbers are in the abstract. The results now say it plainly: at least 0.01% of the runs of two random tasks end in an error, and at most 0.56% |
| M2 | **"Silent" had two meanings.** Our definition says that nobody is told anything new. The text also used it for all errors that nobody notices. But in our pilots, 11% and 12% of the damage came after somebody was told something new, and with Inkling no tool complained there either | An overlap error and a *silent* overlap error are now two definitions. The text says that agents can overlook news, too, and that only a live run shows this |
| M3 | **"50 models" counted some models twice,** because two benchmarks use the same one | The paper gives the number for each benchmark: 24, 22 and 4 |
| M4 | **The comparison of requests was unfair.** "One further request" left out the requests of the runs alone, while the 33 and 20 of natural runs were everything | Both are counted from nothing now: 10 and 11 against 33 and 20. The text also says that the forecast misses the error in 2 of 16 pairs, and that a search of every order on stored replies finds all of them at nearly the same price |
| M5 | **"Better models are not safer" is more than we know.** On the same pairs the correlation is −0.05, but with 24 models the interval goes from −0.44 to 0.36. No proof of a relation is not proof of no relation | "We see no sign that better models are safer", with the interval |
| M6 | **An untested assumption decided about most pairs.** 76% of WorkBench's pairs were never run, because their logs share no written record. If a log had a gap, we would not have seen it. The draft even said that we test this on every pair | New check: 22,000 such pairs in every order, without using the logs. Order never changed anything. On 2,100 pairs that do share a record, the same check finds every pair that the study finds ([numbers](../../runs/recorded-runs/draft-checks.json)) |
| M7 | **The 29% was measured on the runs that had picked the pairs.** That can make it too high | New check: the *other* models that did the same pair right go wrong in 28% of the runs. So it holds, except for double bookings, where it falls from 20% to 1.2%. The paper says both |
| M8 | **Analyses that we added after seeing results were not marked,** although the draft said that everything was fixed beforehand | A list of them stands next to that sentence |
| M9 | **"Recovered" sounded better than it is.** The tools told the agents to look again. Ending like turns is not the same as being right: 74% of the refused runs in the risky pairs are right by the benchmark. In one case the check did harm | All three are in the text, and the abstract says that the tool asked for it |
| M10 | **The test of the forecast is weaker than it looked.** The live agents answered from the same stored replies as the runs alone, so both must agree until somebody is told something new. No two agents ever acted at the same moment | The text says what the pilots test and what they do not. **Later on 27 December** the [live trial](../../docs/live-trial-protocol.md#result) followed: agents that really act at once do go wrong (43% of the runs, 37% foretold), but ten pairs are too few to say how exact the forecast is |
| M11 | **The tables showed only intervals that we know to be too short** | A second line gives those on a logarithmic scale for WorkBench |
| M12 | **"DPOR pays off" is not true everywhere.** In WorkBench with four agents it needs more calls than the simpler search. And 320 large groups were not searched at all, which the text did not discuss | Both are said |
| M13 | **"The textbook argument has a gap" is unfair.** The usual proof states the assumption. It just does not hold for tool calls | Reworded. The text also says now why our search always ends with the condition of the theorem fulfilled |
| M14 | **"Runs alone say nothing beyond that" needs a condition.** It holds if we know nothing about the model. We even use one assumption ourselves, that the number of a new record is only a name | The condition is in the abstract, the theory and the conclusion |
| M15 | **In τ²-bench a second model plays the customer.** The draft did not say so. It also did not say that a pair there counts as soon as one of its 16 combinations of runs does | Both are in the study design and the caption |
| M16 | **How the 20 tool servers were chosen was missing,** and that one reader judged them | Added |
| M17 | **The reply times were called "measured", but not where** | Added: on another open model, in an earlier experiment of ours |

### Open, and why

| | What is wrong | Why it waits |
| --- | --- | --- |
| M18 | **Two live models, one for the checks, and pairs that we picked as risky.** A reviewer will ask for more | Needs the main live study (4.18 to 4.29), and so the team's decisions (4.11). Step 4.39 added a third model, on ten more pairs that we picked as risky |
| M19 | **Only the AI that wrote the proofs has checked them.** Tests on small random worlds help, but they prove nothing | A person has to check them (5.3) |
| M20 | **An AI did every reading by hand:** the kinds of errors, what counts as harm, the 46 pairs, the servers | A second person has to repeat it (4.6, 4.35). The draft marks these places in red |
| M21 | **One benchmark carries the main result,** and 26 of its 69 templates carry all of the errors | Needs another benchmark with a program that knows the right answer after either turn. We know of none, so the paper names this as its largest limit |
| M22 | **WorkBench has one run per task and model** | Only new runs help, for example those of 4.37, which the team has not agreed to |

## Second reading: framing, related work, presentation

### Fixed

| | What was wrong | What we did |
| --- | --- | --- |
| F1 | **The introduction asks a question and does not answer it.** The contributions said what we did and not what came out | Every contribution now ends with its result |
| F2 | **Our own words hide known things.** Readers from databases know a turn as a serial schedule, a lost change as a lost update and a double booking as a phantom | The setting and the kinds of errors name the usual terms |
| F3 | **Related work was one block of 25 papers.** Nobody could see what is closest and what is different | A table of the closest work, and shorter paragraphs by topic |
| F4 | **Two sentences had no source:** that most teams already have runs of single agents, and that agents that work at the same time often work on related things | Removed. The text says that we have no data on the second point |
| F5 | **"Explains why the line runs exactly there" claims too much** about CoAgent's experiment | Only the half that our theorem covers is left |
| F6 | **The example of the introduction is the rarest kind of error,** 4% of them. A reader would expect the opposite | It stays, because everybody understands it, but the results say how rare it is |

### Open, and why

| | What is wrong | Why it waits |
| --- | --- | --- |
| F7 | **It is too long.** ICSE 2027 allowed 10 pages *including appendices*, plus 2 for references. The draft has about 8,900 words of text, 2,000 words of proofs, 8 tables and a figure | The proofs have to move to the package, with a sketch in the paper. What else goes depends on F8 and the template (4.11, 5.8) |
| F8 | **It has five stories.** DPOR is the weakest of them for this paper: pairs are nearly enough, and the improved search found nothing that the usual one had missed | Our proposal: one paragraph on DPOR here, and the proof in the package or in a paper of its own. The team decides (4.11) |
| F9 | **It cannot stay anonymous as it is.** The review is double-blind, and our repository is public, with names | An anonymous copy of the package (5.6) |
| F10 | **The use of AI has to be disclosed in full,** and the draft only has a note there | The authors have to word it (5.8). It has to say that an AI assistant wrote most of the programs, the proofs and the text of this draft |

## Checked, and in order

- **All 58 references** exist, with the right title, first author, number of authors and year. We compared them with arXiv and Crossref again on 27 December. ICSE rejects a paper with an invented reference without a review.
- **New papers:** three more searches on 27 December found none that works out errors from runs recorded alone. One is new to us, TomasuLLM, which runs the tool calls of one agent out of order. It is in [related work](../../docs/related-work.md) now.
- **Every measured number** still comes from a committed report, and a test compares them.
