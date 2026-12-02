# Research log

Keep a dated entry when a discussion changes the research question, a case is screened, or AI assistance contributes to the work. The [technical plan](plan.md) holds the current design. This log preserves the reason for a choice and the evidence that might change it.

## Decisions and meetings · M01–M05

The opening entries were reconstructed from the project documents and Git history on 2 December 2026. They record planning decisions. Meeting dates, attendees and supervisor sign-off have not been established for these entries.

| Date and milestone | Decision and reason | What would reopen it |
| --- | --- | --- |
| 28 Nov 2026 · M01 · documented choice | Use cloud incident response as the main case and reserve shared Git maintenance for transfer. Assigning a single pass issuer largely resolves the college-fest example. In the cloud case, separate owners can still act on stale evidence. Keep the fest as a teaching fixture. [Plan §1](plan.md#1-the-contribution-worth-testing) | Revisit the primary case if the upstream workflow serializes the relevant actions or its documented property cannot be violated by a legal order. |
| 28 Nov 2026 · M02 · pilot proposed for M10 | Test whether adding one truthful return field can make an old schedule suite miss a reachable violation. ParallACT already varies agent visibility and ordering, and RECONTEST already addresses interleavings after a change. The narrower question made it into the pilot in commit `6f333a1`. [Overlap review](research-ideation.md#what-the-closest-work-already-establishes) · [Pilot design](plan.md#reusing-a-schedule-suite-after-a-reply-changes) | Reassess after M10 if a fresh reference finds the same coverage for all preselected representatives, or if an external workflow cannot support the assumed fork. |

**Next design review.** M03 calls for a hand-check of the routing orders. M05 calls for a decision on the pilot’s event boundaries, caller policy and property. Enter the actual review date and outcome when it takes place. For each new entry, include the milestone, who made the decision, the strongest objection, the evidence considered, the follow-up owner and what would reopen the question. If a meeting reverses a decision, link back to its dated entry. [M03](milestones.md#m03-trace-the-incident-on-paper) · [M05](milestones.md#m05-freeze-the-pilot-model)

## External case screening · M04

As of 2 December 2026 the following are candidates. No completed screening or rejection is recorded. [M04 selection criteria](milestones.md#m04-select-independently-sourced-cases)

| Candidate | Disposition | Question to settle |
| --- | --- | --- |
| Sieve RabbitMQ operator example | Pending | Can we replay the original trigger and property? Which agent roles or reply fields would our adaptation add? |
| PASC shared Git workspace | Pending | With the shell-action and auto-commit lock preserved, are two orders legal, and can we recover the recipient’s observations before its next decision? |

For each screening decision, append the date, upstream URL and immutable revision, license, original actors and scheduling boundary, available trace and property, and proposed adaptations. Mark the case accepted, deferred or rejected. For a rejection, state the specific missing evidence or conflicting behavior and what would justify reconsideration. Preserve the upstream record alongside any adaptation. [Plan §5](plan.md#5-workloads-and-independent-checks) · [M11 qualification](milestones.md#m11-qualify-an-external-workflow)

## AI assistance

| Date of record and tool | Task and use of the output | Verification or review status |
| --- | --- | --- |
| 28 Nov 2026 · ChatGPT and Codex | The shared discussion informed the move beyond the fest. Codex assisted with literature discovery, experiment design and drafting the plan, milestones, ideation and writing guide. | The documents link the primary papers used for comparison. Their examples are hand-derived predictions. [Planning decision and shared discussion](plan.md) · [Writing guide](research-writing-guide.md#chatgpt-setup-original-work-and-similarity-reports) |
| 2 Dec 2026 · Codex | Drafted the reproducibility plan from the checkout and research specifications. | Checked the file inventory and internal references. Ran the existing fest snippet in memory and checked its assertions. The study experiments remain planned. [Reproducibility plan](../recreating_result_plan.md) |
| 2 Dec 2026 · Codex | Drafted this retrospective log and checked the publisher guidance linked below. | Dates and decisions were checked against Git history and project files. Researcher review of these entries is pending. |

Exact model revisions and independent human edits for these entries are unrecorded. For future uses, enter the date, tool and displayed version, task or prompt reference, material retained and its location, checks performed, and any human revisions. Record experimental agent calls separately in the run manifests. [Writing guide, research records](research-writing-guide.md#what-to-keep-before-the-manuscript)

This log is the project’s chosen way to preserve the facts needed for disclosure. At submission, check the selected venue’s current instructions. Wiley calls for disclosure of substantive manuscript assistance. The *Empirical Software Engineering* author page and Springer Nature’s group guidance differ on narrow copy editing. [Wiley ethics guidance](https://authors.wiley.com/ethics-guidelines/index.html) · [EMSE author guidelines](https://link.springer.com/journal/10664/submission-guidelines) · [Springer Nature AI guidance](https://group.springernature.com/gp/group/ai/ai-guidance-for-researchers-editors-reviewers)
