# Overview for the team: the six decisions of step 4.11

**Decided on 29 December 2026.** The supervisor left the decisions to the team, and the team follows [these recommendations](response-to-independent-review.md#what-i-recommend).

| | Decision | Different from the recommendation below? |
| --- | --- | --- |
| New rules | Accepted [with changes](order-study-rules-draft.md#what-changed-on-29-december). They are not frozen yet | Yes. The test of the forecast had faults |
| Main paper | The one about overlap errors. DPOR goes to the extra material and the BTech report | Yes. DPOR is not in the main paper. The supervisor agreed to this |
| Final runs | Kaggle, with Qwen3.5-35B-A3B in full and a smaller study with Nemotron 3.5 Lightning | Yes. Two models instead of three |
| Target | ICSE 2028: abstract 23 June, paper 30 June 2027 | The dates below were wrong |
| Double bookings | Apart, and every total with and without them | The second half is new |

What comes next stands in the [checklist](progress-checklist.md#now). **The rest of this page is the overview of 27 December, from before the decisions.** Its numbers belong to the draft of that day.

---

**In short:** with a yes to the new rules, only four decisions are left. I recommend: this is our main paper, we run on Kaggle's free GPUs, we aim for ICSE 2028, and double bookings stand apart.

## First: do we take the new rules?

The [draft of new rules](order-study-rules-draft.md) looks at all pairs of tasks instead of 48 drawn ones. **I recommend yes.** Decisions 3 and 6 then fall away. The price: the paper no longer splits the differences between runs into order and the model's own luck. One of you should read the draft before the meeting.

## The decisions

Numbered as in the [study plan](order-study-plan.md#11-decisions-for-the-team), which says more.

| | Question | I recommend | Why | What speaks against it |
| --- | --- | --- | --- | --- |
| **1** | Is the paper about overlap errors our main paper? | **Yes.** DPOR becomes one of its testing methods | The rule that we agreed on [says so](updated_plan.md#how-k1-and-k2-decide-together). We found [no paper](related-work.md) that works out such errors from runs of single agents. And DPOR saves no model requests once replies are stored ([proof](order-theory.md#t1-dpor-saves-no-model-requests)) | The errors are rare: 0.03% of WorkBench's pairs of tasks are at risk. Until the live study is done, our own [strict review](../paper/reviews/round-1.md) says "major revision at best" |
| **2** | Where do the final runs happen? | **Kaggle's free GPUs,** with Qwen3.5-35B-A3B as the main model | Free, and as far as we can tell we may publish the replies (see below) | There it does 18 of the pilot's 28 tasks. The best model did all 28, but it does not fit there |
| **4** | Is ICSE 2028 the target? | **Yes** | Due around 2 July 2027, so there is time for all runs. ASE 2027 (10 March) is too early. The journal EMSE is always open | The date is from a [community list](https://se-deadlines.github.io/), not official yet |
| **5** | Do double bookings stand apart? | **Yes** | WorkBench's search hides new meetings. So agents book twice even if they take turns, in 34 of 36 such runs of the [pilot](live-pilot-protocol.md#result) | One more number to explain |
| **3, 6** | Do we draw pairs by group, and allow 300 requests per search instead of 100? | **Not needed** with the new rules. Without them, yes to both | Drawing by group makes sure that every kind of error is in the sample | It makes the averages less certain. The higher limit helped no pair in our [rehearsal](order-study-program.md#a-few-pairs-cost-far-more-than-the-limit) |

## Decision 2: four ways

| Way | Money | Time for the main model (38,000 requests) | May we publish the replies? | But |
| --- | --- | --- | --- | --- |
| **Kaggle** | None | 46 hours with Qwen, 74 with Nemotron 3.5 Lightning. About 30 hours a week are free | [As far as we can tell](kaggle-trial-protocol.md#result), yes | One of you should read Kaggle's [terms](https://www.kaggle.com/terms) and [rules of use](https://www.kaggle.com/aup) first |
| Ask NVIDIA | None, one e-mail | About 32 hours at the speed we had last | Only if they agree | The free service became slower, and one model stopped answering |
| A GPU of the institute | None for us | Not measured | As on Kaggle | Somebody has to ask. With 24 GB, the best model does not fit there either |
| A paid host | About $60 to $240 | Not measured | Depends on the host | The price is for the old plan with 56,000 requests |

**Kaggle and the e-mail to NVIDIA go well together.** If NVIDIA agrees, we could publish the replies of the pilots, too, and use the best model as a second one.

## If we wait

- **There are about ten days of slack.** By the [plan](order-study-plan.md#dates), the rules are frozen by 17 January, and the runs last from 18 January to 14 March. Three models need about 6.5 weeks on Kaggle, if the third is as slow as Lightning. After that, waiting costs time for checking and writing.
- **Others could be faster.** The groups behind TMerge and CoAgent already have what they need for similar results.

## After the meeting

Write the answers into step 4.11 of the [checklist](progress-checklist.md#part-4-the-study). Then Claude Code settles the last details with you, freezes the rules (4.16) and prepares the program for Kaggle's sessions of at most 12 hours (4.17).
