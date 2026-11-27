# A five-iteration roadmap for your first research paper

**When can a tester skip some orderings of AI agents’ actions and still find the same bugs?** Start with a case you can solve by hand. Use it to check your tester, then move to workflows built by other people. The results will tell you whether your contribution is a better testing method, evidence about when existing methods work, or both. The [technical research plan](plan.md) contains the full experiment design.

## 1. Build one experiment whose answer you know

At a college fest, the ID agent and the payment agent check one approved student. Each ticks its own box and sees its tool’s reply. The pass agent waits for both to finish, then issues one pass. The rule is **exactly one pass for the student when registration ends**.

Give the payment agent one deliberate mistake. If its reply shows *both* checks, it issues an extra pass immediately. For this first exercise, each worker finishes its check and reaction together. There are only two possible worker orders. Try each with a tool that replies “Saved” and a tool that returns the current list of checks.

| Tool reply | First → second | ID agent sees | Payment agent sees | Payment agent does | Final passes | Passes after repair |
| --- | --- | --- | --- | --- | ---: | ---: |
| Acknowledgement | ID → Payment | Saved | Saved | Finishes | 1 | 1 |
| Acknowledgement | Payment → ID | Saved | Saved | Finishes | 1 | 1 |
| Check list | ID → Payment | ID | ID and Payment | Issues a pass | 2 | 1 |
| Check list | Payment → ID | ID and Payment | Payment | Finishes | 1 | 1 |

**Why the duplicate appears.** In the third row, ID has already finished when the payment agent ticks its box. The payment agent sees both checks and issues a pass. The pass agent then issues the scheduled pass. In the fourth row, the payment agent has already finished by the time both checks exist. Removing pass issuance from the payment agent repairs all four cases.

You can run this Python 3 example locally. It prints both workers’ observations and the issuer of every pass, including the extra one.

```python
def run(order, detailed_reply, faulty):
    checks = set()
    replies = {}
    issuers = []
    for worker in order:
        checks.add(worker)
        reply = tuple(sorted(checks)) if detailed_reply else "Saved"
        replies[worker] = reply
        if faulty and worker == "Payment" and reply == ("ID", "Payment"):
            issuers.append("Payment")

    if checks == {"ID", "Payment"}:
        issuers.append("Pass agent")
    return replies, issuers


id_first = ("ID", "Payment")
payment_first = ("Payment", "ID")
cases = [
    (id_first, False, 1),
    (payment_first, False, 1),
    (id_first, True, 2),
    (payment_first, True, 1),
]
for order, detailed, expected_count in cases:
    replies, issued = run(order, detailed, faulty=True)
    repaired_replies, repaired = run(order, detailed, faulty=False)
    assert len(issued) == expected_count
    assert repaired_replies == replies and repaired == ["Pass agent"]
    print(order, replies, "issued by", issued, "after repair", repaired)
```

**Finish this iteration with** the four predictions, the actual output for the faulty and repaired cases, and your own paragraph explaining the difference. The script enumerates the toy cases. Implementing DPOR and measuring its speed come later.

## 2. Establish what your paper could add

Read these three papers with the fest example in mind. For each, write a short note on what the authors tested, what they found, and which part of your question remains open.

| Start with | What to look for |
| --- | --- |
| Observer-aware DPOR | Find an example where a later observer makes an earlier ordering significant. Describe which parts of your proposed skip rule are already handled by the published method. [Albert et al.](https://research.monash.edu/en/publications/optimal-dynamic-partial-order-reduction-with-context-sensitive-in/) |
| Verified agent concurrency anomalies | Read the lock-protocol check and the LangGraph ToolNode experiment separately. Identify which component was checked and which steps used real model-emitted calls. [Khan, especially §§ IV-J and V-L](https://arxiv.org/html/2606.17182) |
| Delivery timing and agent decisions | Examine how the authors measured ordinary variation by running the same order again. Use that control when you test a live model. [Ren et al.](https://arxiv.org/abs/2610.26310) |

**Candidate contribution.** Keep the workflow fixed, change one field in a tool’s reply, and measure how that change affects the orders the tester must explore to retain the same bugs. Existing implementations include DPOR for executable actors and POR for classical agent programs. The [implementation audit](plan.md#2-prior-work-and-the-remaining-claim) explains why a broad claim of being first would be difficult to defend.

**Finish this iteration with** the three reading notes and a one-paragraph contribution claim. Discuss them with a software-testing or formal-methods mentor. Ask for a workflow where your rule might incorrectly skip the only failing order.

## 3. Collect the results a reviewer will want to see

Expand to the three-agent pilot in the plan. Keep it small enough to run every legal ordering. This exhaustive run is your *reference answer*. On the same inputs, compare ordinary read/write DPOR, a strong observer-aware method and your proposed rules. Keep the property, tool behavior and agent decisions available at each input consistent across methods. [Workloads and baselines](plan.md#5-workloads-and-independent-checks)

| Reviewer’s question | Evidence to save |
| --- | --- |
| Did you save work? | Raw schedule counts and total elapsed time, including the time spent deciding what can be skipped. |
| Did you find the same bugs? | Compare the actual bug IDs from each method with the exhaustive set. List every missing or unexpected bug. Include a repaired, bug-free workflow. |
| What caused the difference? | Save two runs from the same starting point. Mark the first different tool reply, the next agent action and the first violated rule. |
| Does this matter outside the example? | Test a workflow from an independent source and confirm that your adapter allows the same orders and observations as the original. Record any modifications. |
| Could the model have changed its mind anyway? | Run the same order repeatedly with the live model. Compare that variation with what happens when you reverse the order. |

**Finish this iteration with** a results table, a replayable failing trace and a plain statement of your limits. Testing every order in a small, closed workflow lets you say exactly which bugs you preserved *there*. To guarantee that a skip rule is safe across a wider class, explain why swapping the actions preserves their availability, what each agent sees, future decisions and the safety rule under your stated assumptions. [ACM SIGSOFT benchmarking guidance](https://www2.sigsoft.org/EmpiricalStandards/docs/standards?standard=Benchmarking)

## 4. Let the results change the paper

Before a substantial run, log the date, code and data versions, your expectation, what you changed and what outcome would change your mind. Afterwards, record what happened and why you chose the next run. If the pilot reveals a pattern, freeze the proposed explanation and test it on fresh workflows that you did not use to develop it.

| What you observe | Direction to take |
| --- | --- |
| Your method preserves every reference bug and saves time against strong baselines. | Pursue a **methods paper**. Test where the gain holds and where the overhead outweighs it. |
| Existing DPOR performs just as well, but return design consistently changes testing cost or bug coverage. | Pursue an **empirical paper**. Demonstrate the effect across independent workflows and explain which API design choices matter. |
| Your tester skips the only failing order. | Save and simplify the trace. Narrow or repair the rule, rerun the original case, and test it on fresh cases. |
| The apparent gain disappears outside the toy workflow. | Report the boundary. Revisit the research question before investing in a broad publication claim. |

Once the tester is trustworthy, evaluate Jev as an optional ranking experiment. Give it the same search budget and information as a cheap heuristic. Measure time to the first confirmed bug **including API latency**. Keep all required orders eligible for testing. Record a tie or a loss alongside a win. [Jev experiment design](plan.md#6-where-jev-earns-its-place)

**Finish this iteration with** one sentence stating what the evidence supports, the strongest counterexample or limitation, and a fresh-workflow result testing that conclusion.

## 5. Write, reproduce and submit

1. **Draft methods and results first.** Show the main comparison table, one bug trace a reader can follow and a case where your approach gives little benefit. Write the introduction around the result you actually obtained. Specify which findings come from scripts, bounded replay and live LLMs.
2. **Have someone reproduce the table.** Give them the code, pinned workflow and model versions, settings, raw results and commands. Ask them to start from a clean checkout. Fix any step that depended on information only you knew.
3. **Choose a journal that fits the evidence.** *Software Testing, Verification and Reliability* is a candidate for a testing method with a bounded argument and practical evaluation. *Empirical Software Engineering* is another option if the main result is a substantial study across workflows. [STVR scope](https://onlinelibrary.wiley.com/page/journal/10991689/homepage/aims.htm) · [EMSE scope](https://link.springer.com/journal/10664/aims-and-scope)
4. **Prepare the submission.** Cite the methods, proofs, code and cases you reused. Check the chosen journal’s current policies on data availability, authorship and AI-use disclosure. Get co-author agreement and submit the manuscript to one journal at a time. [Example author guidelines](https://link.springer.com/journal/10664/submission-guidelines)
5. **Respond to review.** The editor screens the paper and may invite reviewers. For every revision request, give the change and its location, the additional result, or a reasoned response supported by evidence. [Wiley’s peer-review process](https://authors.wiley.com/Reviewers/journal-reviewers/what-is-peer-review/the-peer-review-process.html)

**For your first project discussion, bring the four-row fest table, the repaired control and your explanation of the duplicate.**
