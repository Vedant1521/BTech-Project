# Independent check of replay, probability and continuation

- **T5 needs a complete shuffle.** Every prefix up to the first changed observation is determined. A short prefix need not finish.
- **T7 needs a faithful clock and an observable event.** The crossed average works for a fixed target. Its cells share evidence.
- **T10 needs fresh draws of both content and delay at the right histories.** It gives one run's distribution. It does not specify a joint experiment across alternative worlds.
- A refusal can be the first changed observation. Charging time for the check can matter even when it approves.
- Make exact observations primary. Report renamed IDs separately unless the stronger symmetry below is justified.
- The main statistical issue is the single random start used to sample continuations. Change the draw or change the uncertainty calculation.
- I derived the arguments first, then checked the text and code. Earlier work exposed some arguments. This is an AI review, not human verification.

## Reading guide

Line numbers refer to the working tree at review, based on commit `8eb9bc9`. **T** means [order-theory.md](order-theory.md), **R** means [the rules draft](order-study-rules-draft.md), **P** means [the program notes](order-study-program.md). Script names below are relative to `scripts/`. The private argument is in `runs/codex/derivations.md:1–9`. The exact examples use only the Python standard library in `runs/codex/exact.py`. No new service observations were made.

I call a step **correct** when it follows under the stated setting, a **gap** when an extra condition or argument is needed, and **wrong** when the unqualified claim has a counterexample. The numbered checks below follow the sentences in the source in order.

## What has to be held fixed

T21–28 and T34–44 mix three experiments. First, fix the agents' choices and compare orders. Second, draw agents and clocks for a population probability. Third, estimate that probability from a finite collection of runs. A statement in one experiment needs an argument before it applies in another.

| Source | Check and repair |
|---|---|
| T21–22 | **Correct** if state includes allocators, visibility, sorting, clock inputs and any monitor memory. Start every comparison from the same snapshot. An observation is exactly what the agent sees, including error responses. |
| T23–25 | **Gap.** Index one fixed policy by agent, task and random tape. A tape is a list of random choices prepared in advance. Given a tape the history determines the next action, buffered calls and stopping. Include system prompt, schemas, user simulator, own outputs and request limits in the reconstruction. Distinguish two occurrences of an identical request. The list of tool replies alone is sufficient only if everything else is recoverable. |
| T26,28 | **Gap.** Separate an arbitrary prefix, a complete shuffle of solo calls and a schedule that keeps choosing an enabled agent until all finish. A turn runs each agent to termination. Specify a finite bound or almost sure termination, including empty traces, errors, caps and pending batches. Say which incomplete runs are counted. |
| T27 | **Correct** for a frozen projection of final records. Fix equality, grading and the handling of wording and identifiers first. A projected match can conceal a user-visible difference. |
| T42–44 | **Wrong** as a universal verification claim. Passing a sample of disjoint controls cannot certify deterministic tools, complete logging or absence of side channels. R53 and `study_after_news.py:249–268` sample controls and test the first eligible runs. T43 is a property of the abstract policy under a fixed tape, not evidence about server isolation. |

## T5 — exact replay

**Claim I would use.** Given finite solo traces including stops, the same starting state, A1 and fixed A2 policies consistent with the traces, take any shuffle using each recorded call once in local order. If every replay response matches literally, executing the policies in that order is possible, ends there and gives the replay's state. For a shorter shuffle the conclusion is about its prefix only. This says nothing about how probable the order is, whether the final state is desirable, or what a fresh sample will do.

### Independent proof

1. Write the length of trace i as mᵢ. After j steps let kᵢ be how many entries of i have occurred. Maintain two facts. The replay and execution have identical state. Each agent has its first kᵢ solo responses, and hence its recorded local state for that prefix.
2. At zero, reset and the chosen policies give both facts. An agent with zero calls already has its terminal history.
3. Suppose the next entry is i. By the shuffle condition kᵢ < mᵢ. Its next call exists and is the recorded one, even if it was issued in a batch. The same state and call give the same tool reply and effect by A1.
4. If the reply differs from the solo response, both executions reach that same first difference. Stop this argument there. Otherwise advance only kᵢ. The two facts now hold one step later.
5. At the end of a complete shuffle every kᵢ equals mᵢ. Agreement includes the stop decisions, so nobody has another call. The argument used no off-trace choice and therefore works for every consistent policy.

### Text audit

T64–66 correctly define the traces and literal mismatch. **T68 is wrong for the definition at T26.** Two agents each make one constant write and receive “OK”. The list containing only the first agent has no news but leaves the other enabled. No probabilistic assumption fixes this.

| T70 sentence | Check |
|---|---|
| 1. Induct over the order | **Correct.** State both facts in step 1. |
| 2. Agreement at the start | **Correct** with common reset and empty histories. |
| 3. Assume agreement and take i's next call | **Gap.** Taking the call presumes enabledness. Choose the next shuffle entry first and use the strict inequality in step 3. |
| 4. Its history is the solo prefix | **Correct** using no news so far, not just equality of the two shared states. |
| 5. A2 gives the same call | **Correct** for a fixed policy, including its pending batch. |
| 6. A1 gives the same transition | **Correct.** Also record that any mismatch would be simultaneous. This stronger prefix fact is used by T7. |
| 7. After its last call it stops | **Gap.** True locally, but the list must exhaust all traces. Include zero-call agents and a final reply that produces no tool call. |

T72 is correct if both writes acknowledge without revealing the old value. A write returning its predecessor may supply news. T110–118 correctly deduce that a turn explaining a silent outcome must itself have no news, since it must give identical observations. Test both whole-agent shuffles. This proves the **explanation** test, which is weaker evidence of harm than comparing final states against both actual turns.

### New numbers, T74

1. **Correct.** A concurrent allocation may change a returned identifier.
2. **Gap.** This changes a later request only if there is one and it carries the identifier. A pending second tool call need not require a new model reply.
3. **Gap.** The caution about an arbitrary stored reply set is justified. A6 about actions alone does not establish the timed probability statement. For a distributional claim require that replacing fresh names consistently transports the **whole conditional distribution** of future actions, stops and times. Matching marginal next actions is insufficient. For a fixed-set claim require the stronger fact that each particular fixed policy respects the replacement.
4. **Correct** to distinguish literal matches. Verify both rates are really emitted. `study_orders.py:86–102,174–194` tracks a current map and can remove entries. A final empty map alone need not prove no earlier change. `study_after_news.py:138–168` uses settled paths. Keep a permanent flag for any byte difference and a separate flag for valid renaming.

Use a one-to-one map per name type and scope that fixes old names. Never collapse two distinct live IDs, lose an equality test, conceal a changed old record or rewrite arbitrary numbers in prices and dates. Check references inside subsequent results and the judge. The replay must actually run translated calls on the new state. If IDs affect sorting or visibility, compare that observation too. A model that writes only for odd IDs distinguishes 1 from 2. Even if it always writes, a delay of 1 versus 3 moves it across a competing write at time 2. A6 in its action-only reading permits that second failure. For T10 resume from the first changed **request** unless the entire resumed state can be transported. The cheap safe analysis treats any literal response change as news.

## T7 — probability from solo runs

**Claim I would use.** Fix tasks, the initial state, a rule for starting and scheduling, and an event E computable on a no-news path from its final result and solo traces. Draw independent agent tapes including their local timing behaviour, and scheduler randomness with the specified law. The solo execution must expose the same next call and readiness time as in overlap while local history matches. The scheduler must use only those exposed data and the simulated past, with the same tie-breaking and any modeled queue. Then replay gives P(no news and E). This is a joint probability, not P(E given no news) and not a theorem about the frequency of real workplace tasks.

### Independent proof

Put the two experiments on one probability space by using the same random choices in each. For each agent generate its solo trajectory including delays. A delay can depend on the message and the reply itself. Keep these together. Draw any start offsets and tie breakers once.

At the beginning the same agents are ready at the same times. Induct as in T5, adding the fact that the ready queue, pending calls and known clock state agree. Since the scheduler has the same inputs, it chooses the same next agent. The tool transitions therefore agree. If there is a mismatch, the indicator of “no news and E” is zero in both experiments. If there is no mismatch, the agent's next delay and call agree and the queue advances consistently. At termination all inputs of E match. The two zero-or-one indicators agree for every coupled draw. Their averages therefore agree. Independence is used only to generate the required joint law from **separate** samples. If the correct dependent law can be generated directly, the coupling still works.

### Text audit

T94 is motivation. T96 needs the timing and observability restrictions above. T98 is sound under those restrictions. A clock chosen after seeing the outcome would change the experiment.

| T100 sentence | Check |
|---|---|
| 1. Draw functions and timing | **Gap.** Specify their joint law, including dependencies within each agent. Do not redraw a faster clock for long replies. |
| 2. Generate each counterfactual solo trace | **Correct** with the same tapes and reset. |
| 3. Invoke T5 until news | **Gap.** T5's conclusion assumes no news. Use its prefix induction and prove readiness matches. Invoking just its conclusion here would be circular. |
| 4. News indicators and silent outcomes agree | **Correct** by simultaneous first mismatch or exhaustion. |
| 5. E then agrees | **Correct** if E uses the same solo traces, fixed judge and observable result. A rule requiring unobserved continuations has no free evaluator. |
| 6. Average and infer independence | **Correct** for the product of independent local tapes. With a common session environment condition on it first, then average sessions according to the target. |

### Three consequences checked separately

**T104, first sentence — correct for a fixed product sample.** Let h(Xᵢ,Yⱼ) be the indicator, or its average over the intended timing. Every cell has expectation p if the two sides are independent and representative. Summing these n² expectations and dividing by n² gives p. This argument uses linearity, with no claim that cells are independent. For n = 2 and h(X,Y) = X a fair bit, the four cells are X₁,X₁,X₂,X₂. Their mean has variance 1/8, twice the 1/16 from four independent bits. Pair estimates sharing a task also covary.

**T104, second sentence — correct as a trace count.** For k distinct tasks use one independent trace per task per cell and nᵏ cells. Repeated copies of the same task require independent copies or distinct indices. Computing all cells can still be expensive. The claim supplies no precision guarantee, no protection for winners chosen on those cells and no unbiasedness for a random ratio. Fix tasks beforehand or say the analysis conditions on the selected bank. Re-estimate selected forecasts with fresh data.

**T105, first sentence — correct.** Split an error into disjoint cases with and without news. The second mass lies between zero and the mass of news. **Second sentence — wrong in general.** Both endpoints are available only for a replay-observable silent event. Consider two agents that read 0 and overwrite with 1 and 2 respectively, both with constant acknowledgements. Both read before writing, ending at 2. Suppose a joint task requires both updates and rejects this result. In each turn the second reader sees a new value. It could repair to 3, or overwrite with its usual value. In the latter world at least one turn ends at 2. The same silent traces now give different strict damage labels. T8a decides whether a turn matches observations and result. It cannot decide whether a turn with different observations still ends at 2. For damage a safe free lower bound is zero unless a stronger invariant is proved. The ordinary silent-error mass plus news is an upper bound.

**T106 — correct as a counterexample to a guarantee.** If both use one fair coin the two outcomes always collide. Of four independent outcomes two collide. Dependence need not change every event. A5 is sufficient for the product calculation, not logically necessary for every instance.

## T10 — continuing a recorded prefix

**Claim I would use.** For a fixed task set, fresh representative solo traces and one specified causal scheduling policy, replay an agent only while the full local input and request occurrence agree. Resume from its actual state at divergence using the correct conditional distribution of the next reply **and elapsed time**, including any persistent local state. Keep pending calls and unconsumed service times intact. Then the simulated logical execution has the same distribution as a fresh execution in that model. This covers observables of the logical path. A cache-hit count, actual wall time saved or the outcome of an unchosen turn is outside that claim.

### Independent proof

Think of each model call as a recipe which takes the current complete request and a fresh random number and produces a response and a duration together. A richer recipe may also update private state. It works only if we restore that state or sample from its correct conditional law. For the simple proof assume no such hidden state.

1. Fix the external inputs. Before starting, assign independent random numbers to the nodes of each agent's possible request tree. A node includes the full local path and occurrence index, so asking the same text twice along a path is two draws. Replaying that very node in another order can deliberately share its draw.
2. Generating the solo path examines one node at a time. Whether the next node is visited is decided before its random number is examined. For any particular finite path, requiring exactly that path constrains only the examined numbers. Thus, conditional on that path and its outputs, numbers at other nodes retain their original laws. For continuous durations use conditional distributions, or reveal the numbers sequentially instead of conditioning on individual times.
3. Couple an ordinary run using those trees to the resumed run. Through matching local inputs both use the same node, so the same output and delay. A request in flight remains in flight if the other agent gets news. A refusal can change the history even while leaving business state unchanged. Preserve tool-call batches and their order.
4. At a new node, ordinary execution would read a number unused on that solo path. Replacing it with an independent number has the same conditional law. This holds at each new node. The scheduler sees only information that would actually have been available. With the same transition rules the next state has the same law. Induct through the bounded execution.
5. Average over the original solo paths. This last step matters. Given a stored first response of heads, reproduction always starts heads. An unconditional fresh run starts heads only half the time. If paths were selected for success, or to give news, condition the target on the same selection or reweight it. Independent fresh continuations do not undo selection.

**Why the timing qualification changes the theorem.** One agent has two independent fair reply bits. Its two delays equal the same private speed, 1 or 3 with equal chances, independent of all other agents and of the bits. There is news between requests. Restart on a fresh server which redraws the speed. Fresh continuous execution always has equal delays. Restart has equal delays with probability 1/2. A1, A2, cross-agent independence and A7 about reply content can all hold. A competing tool ready at elapsed time 3.5 now sees the second call first with probability 1/4 instead of 1/2. Preserve the conditional delay law or restrict the statement to exogenous schedules. This also explains why “for every timing” cannot mean conditioning on a timing selected using future outputs.

### Text audit

T157–161 have the right construction for one logical run with the corrections above. If no action is left after news, no further model call may be necessary. T6's lack of a universal guarantee does not demand a request in every such case.

| T163 sentence | Check |
|---|---|
| 1. Pre-draw replies | **Gap.** Index by local occurrence and possible path. One table entry per distinct string unintentionally ties retries. |
| 2. Independent draws by A7 | **Gap.** Independent innovations, yes. Realized replies to successively chosen requests can be correlated. If the second request asks to echo the first bit, both answers coincide. |
| 3. The solo path visits some requests | **Correct.** Use a complete path including termination. |
| 4. First fixed, each reply decides next | **Gap.** Fix initial environment, tools, user messages and scheduler inputs. A model output alone may contain several calls, a stop or a request for clarification. |
| 5. Path reveals nothing else | **Correct** under step 2's non-anticipation argument. Selection using other traces or their outcomes can change the conditioning. |
| 6. Remaining replies independent | **Correct** for unseen innovations conditional on the exposed path. The realized adaptive outputs need not be independent. |
| 7. Replace exactly the others | **Gap.** Replace only newly needed occurrences, preserving any pending output and using the current full input. If histories can merge, use an explicit occurrence policy. |
| 8. Distribution unchanged | **Correct** for those innovations conditional on the exposed path. Average over that path to compare with an unconditional run. |
| 9. Extend to timing by A5 | **Wrong** without a delay assumption within each agent. See the private-speed example. A5 speaks about other agents. |
| 10. A1 and A2 give the rest | **Correct** once scheduling, queue state, full requests, stopping rules and randomness are accounted for. |

T165 is correct for literal equality and a fixed policy with identical requests. New IDs can invalidate the literal premise even when a score ignores them.

T167's one-run warning is **correct**. The assertion that sharing one set is the only way to get a joint theorem is **too broad**. Independent complete replicates also admit one. A shared prefix generally induces dependence, although a constant prefix or a statistic ignoring it need not. Its fair-coin calculation is **correct**. Its last inference has a **gap**. Averages are unbiased only for the specified marginal law with appropriate weights. Even conditional on the stored bank, independent suffixes do not make correlated choices of prefixes independent. A common session shock can also remain. The cited paper is unnecessary to this argument and I did not verify it.

T180's hidden coin is a **valid counterexample** if the request does not carry the bit and the fresh server samples again. The two disagree with probability 1/2, not inevitably. A private thought that is discarded before the next request in both experiments is harmless for this point. Persistent memory outside the request is the danger.

### Alternative worlds and checks

R41–44 define two different outcomes. For silent errors a serial explanation needs the same observations and result. For strict damage the final result must differ from **both** turns even if their observations changed. For post-news errors and damage, the counterfactual turns themselves may consume new replies.

One-run equality alone never fixes a joint law. Two fair outcome bits can always agree, agree half the time or never agree, with identical marginals. A claim about a run matching a turn, or about “only with checks”, depends on that choice. **Define an experiment** with an independent tree for each agent and draw, shared at identical local nodes across the overlap, its two turns and the checked branch. Use independent innovations at distinct nodes, even if two prompts happen to have the same text after truncation. Preserve the same task, randomization and eligibility in all worlds. Under the strengthened assumptions the tree proof extends by revealing the union of visited nodes once. This is a chosen comparison of simulated worlds. It does not identify how a particular real user would have fared. A difference of marginal rates can be estimated without a unique coupling, but per-run switches and damage labels cannot.

**Can T10 be used with checks? Yes, with conditions.** Add each agent's knowledge to tool state. Make the check and write one deterministic atomic step. A refused write must have no leaked side effect, and the refusal must enter the observed transcript. Prove that checks never change a solo run or either turn if those are reused, including messages, checks of earlier reads and timing. Otherwise replay those baselines with checks too. A pending batch is not automatically cancelled. New decisions use the true refusal history. A check that delays successful calls can reorder the agents without refusing. Then R62's three strata omit affected runs, so either fix approval overhead to zero as a modeling choice or add those runs and measure delays.

`study_checks.py:50–69,73–94` stores knowledge, rolls back a refused transition, shares agents and compares both outcomes with plain turns. `study_after_news.py:316–342,352–363,392–406` reconstructs the solo histories, assigns draw-specific continuations and invokes turns. `OwnReplies` looks up messages only. Within a fixed agent the tools and settings must be invariant and histories must uniquely identify occurrences. Verify these invariants and the no-refusal-in-turn assertion with generated positive and negative cases. Another pitfall is R62's “needless” label. `study_after_news.py:146–157` puts all news in its own stratum and uses ordinary error before strict damage is known. That label denotes a sampling stratum. Count actual refusals on undamaged baselines across **all** strata separately.

**One reporting error to fix.** P294 and `study_checks.py:197–215` explicitly include silent errors outside the affected strata without determining whether a turn leaves them. If the unaffected mass contains b ordinary errors that fail the strict damage test, both displayed levels are inflated by b. The paired difference still cancels b under the assumed invariance. Anchor the unchecked absolute level to L1's strict damage estimate and add the paired difference to get the checked level, accounting for shared draws in uncertainty. Alternatively show only the difference. The cost summary in `study_checks.py:220–239` counts refused runs and estimates extra replies separately.

## From the theorem to a rate

### T169–178 line by line

**T169–171, correct with one population.** Specify pair weights, eligibility, solo draws, timing and branch coupling. Write N for news and D for the event. The event D is the disjoint union of D with no news and D with news. Put f = P(D and no news), w = P(N) and, if w > 0, c = P(D given N). Then

> p = P(D) = f + w c.

At w = 0 the contribution is zero and c is undefined. Across pairs with weights aᵢ summing to one, use f = Σaᵢfᵢ, w = Σaᵢwᵢ and c = Σaᵢwᵢcᵢ / w. An unweighted average of pair-specific cᵢ usually differs. If only one of two equally weighted pairs ever has news, it supplies all continuations.

**T173, gap.** For the replay-observable event one obtains exact masses **in the stored bank**, or estimates for the generating distribution, with no extra model calls. T7 does not supply population constants from a finite bank. For strict damage write e for the ordinary silent-error mass, d for the fraction of those errors surviving the serial comparison, and cᴅ for damage given news. Then pᴅ = e d + w cᴅ. The extra sample for d in R59 is essential. `study_after_news.py:505–541` implements the two terms.

**T174, correct for a specified sample.** For a fixed bank draw independently from its distribution conditional on N, then resume under T10. Each outcome Z has mean c. With fixed w and f, the expectation of f + w times the mean of the Z's is f + wc. Independence is not required for this expectation if the average inclusion weights are correct. Incorrect selection or an uncorrected ratio can bias it. If the bank changes, the conditional expectation must be averaged over banks before claiming population unbiasedness.

**T175, correct for the continuation component with independent identically distributed binary draws.** Since Z² = Z, its variance is c − c². For n independent draws, add n variances, divide by n² and multiply by w². The square root gives w√(c(1−c)/n). Completing the square gives c(1−c) = 1/4 − (c−1/2)² ≤ 1/4. A small absolute error may still swamp a rare event. For independent draws of d and cᴅ add e²d(1−d)/m to w²cᴅ(1−cᴅ)/n for the conditional variance. Include covariance if samples overlap.

For dependent draws add twice the sum of pairwise covariances inside the variance of the sum. For a random bank B, total variance equals the **mean of the conditional variances plus the variance of the conditional means**. The second term includes task selection, shared traces, timing, and estimated weights. For example a fixed fair prefix used repeatedly with no suffix uncertainty gives conditional variance zero but variance 1/4 across banks. Neither a large cell count nor more continuations fixes that.

**T176, correct as a variance comparison only.** Solve p(1−p)/M = w²c(1−c)/n for M, for a positive denominator. This compares independent whole binary runs to the continuation component with f and w fixed. It says nothing about equal cost, effective model requests or full precision when estimating the bank or d. At c equal to zero or one the division is undefined. A sample with no errors does not establish a population zero.

**T178, reasonable approximation.** Substituting the printed inputs gives p = 0.00065 and M ≈ 47,719 for n = 200 (`runs/codex/exact.json:84`). The 10% input is hypothetical. I checked the arithmetic, not the provenance of the aggregate WorkBench inputs.

### A concrete failure in the current sampling design

`study_after_news.py:292–313,392–406` places equally spaced points after **one** random offset. Its expected count for each interval is proportional to interval length, because shifting the grid uniformly through one spacing covers the whole line once in expectation. This supports weighted means over random starts. It does not produce independent binomial samples.

Put four equally weighted candidates in order with fixed outcomes 0,1,0,1. Draw two with that grid. The two possible samples are 0,0 and 1,1 with equal probability. The mean is right and its variance is 1/4. Two independent draws give 1/8. With 2n alternating candidates the chance of seeing no events stays 1/2 even when the true rate is 1/2. Thus a zero-event bound computed as if the probability were (1−c)ⁿ can fail badly. This is an existence example, not an estimate of this project's actual undercoverage.

**Cheapest repair.** Draw independent uniform positions with replacement on the same weighted list, give each draw a separate suffix stream and keep paired branches within each draw. Alternatively use independently randomized replicate grids and estimate between-grid uncertainty. Recheck coverage under the chosen design. For L3 each draw has a signed value −1, 0 or +1. If the probabilities of +1 and −1 are u and v, its variance is u+v−(u−v)². The two indicators have covariance −uv. `study_checks.py:145–156` combines distances as independent. Exact individual limits do not guarantee exact coverage for their difference. A simple conservative repair under independent sampling is simultaneous binomial limits with the error budget divided among all nonempty stratum/sign cells, then sum weighted lower-minus-upper and upper-minus-lower endpoints. Calibrate again at both Holm levels.

## What breaks when each assumption is removed

Each row varies one premise of the relevant argument. Some premises are properties of the mathematical setting itself, so a counterexample can require stepping outside that setting.

| Premise in T34–40 | Necessity and smallest example |
|---|---|
| A1 deterministic, atomic tools | T5 as stated needs equivalent transitions. A fresh coin written silently with an “OK” response can leave opposite states in live and replay with probability 1/2. A non-atomic increment split into read and write lets two calls lose one addition even though either atomic ordering adds two. T7/T10 can handle extra randomness with explicitly coupled or correctly resampled tool transitions and the right event boundaries. |
| A2 local policy | With identical replies, write the opposite bit if another agent is active. A solo trace cannot reveal this change. All three uses of the matching-prefix argument fail unless the signal is modeled. |
| A3 complete log of touched records | Not needed for the three proofs with full replay. Crucial for pruning. A search for an empty slot reports no existing row, another agent inserts a booking, and repeating the search changes the answer. Track predicate reads and absent keys, or replay uncertain pairs. |
| A4 some state-changing call always exists | Unneeded for all three. A read-only database satisfies their conclusions. This assumption concerns a different impossibility argument. |
| A5 independent agents and portable timing | Unneeded for T5 with fixed policies and order. For T7 use the shared coin at T106. For T10 independent restarts lose a shared hidden coin. A server queuing a second write behind another request can change which agent reads first even when the text is unchanged. A faithful joint simulator can replace independence. |
| A6 name symmetry | Unneeded for literal versions. The odd-ID and speed examples at T74 break normalized replay. For T10 an actual changed request can simply be sent afresh. |
| A7 fresh conditional draws | Unneeded for T5 or T7 if each whole local policy, including memory, is sampled correctly and matches through the prefix. T10 fails for a persistent hidden coin if restart loses it. Restoring full conditional state is sufficient. |

## What the real implementation establishes

The following are potential failures and proposed diagnostics. I did not run a live server.

- **A2.** `src/live_agents/task_agent.py:46–95` reconstructs a local conversation from opening messages, saved outputs, tool responses, pending calls and later customer lines. This is good evidence for determinism within a reply set. Timeouts, truncated history, changed schemas or outside communication can break it. Compare full serialized requests and stop reasons on restored prefixes. `study_together.py:436–452` checks the actual action order and replay result on silent runs. It cannot show what the same sampled agent would have done alone with a different load.
- **A5.** Two overlapping pairs use four slots in the trial ([trial protocol](live-trial-protocol.md), lines 19–21 and 31–34). `study_together.py:173–205` starts threads, serializes tool use and timestamps completion. Slot contention, token lengths, batch composition and tool-lock waits can correlate the clocks. `study_orders.py:301–305,374–402` schedules by model seconds in the own-time regime. This does not simulate the whole shared queue. Compare delays, call counts, time to first write and simultaneous load by session and phase. Log starts, finishes, waits, retries and queue occupancy where possible. A null diagnostic cannot establish independence.
- **Seeds and caching.** `study_sessions.py:46–54` and `run_own_model.py:53–61` derive a 31-bit seed from a key. `src/live_agents/k2.py:130–139` uses request bytes, arm and draw. `src/live_agents/task_agent.py:32–43` uses the same arm for reply sets. The seed space permits collisions. Identical requests in the same set can share a key even across actors. Audit actual cross-agent keys, seeds, draws and request occurrences, including retries and branch reuse. Namespace independent agents and occurrences. A distinct seed alone cannot prove independent server behaviour.
- **A6.** Check raw responses alongside normalized ones, including later references, dereferences, reuse and changed ordering. Count separately every run where normalization changes classification. A transcript can reveal inconsistent transport. Testing whether a model systematically changes behaviour under alternative IDs needs matched interventions. Raw logs alone cannot establish that symmetry.
- **A7.** `src/live_agents/k1.py:221–232` sends selected reasoning fields back. `study_service.py:47–73` checks identical replies, reported hidden tokens and unfamiliar fields. R52's repeated requests are a useful alarm. Identical text can also arise from a concentrated distribution. Unreported cache hits or server memory can pass. Compare restarted and uninterrupted continuations at matched prompts, stratified by session, with independent seeds. Check whether thought fields affect future calls and whether the server actually consumes them. Either document a stateless interface or narrow the inference to the emulated policy.

## Does the study use the results correctly?

| Draft rule | Assessment and required boundary |
|---|---|
| 5, R58 | **Reasonable model, conditional on timing transport.** Keep reply and duration together. `study_after_news.py:178–181,206–235` groups equal calls but uses distinct own-time cells and caches by resulting order. This is valid when order and arguments determine observations and grade. Include tool latency and tie policy or declare zero simulated tool cost. Compare general timings separately. The early return at lines 134–135 and 209 needs A3, unlike T5. |
| 6, R59 | **Needs a sampling repair.** A continuation belongs to the unchecked news distribution. Weight by pair mass and conditional cell probability. Use independent draws as above and preserve the silent-error serial sample. Report both sources of uncertainty. If a stratum is empty, give its zero mass and no conditional rate. The other databases lack the joint judge (R43–45). |
| 7, R60 | **Good separation of screening and evaluation.** A maximum among noisy forecasts will often overstate risk. New draws protect the selected-pair test, not extrapolation to unselected tasks. `study_after_news.py:208,241–245,273–285` uses observed successful solos for screening. `study_together.py:144–163` rounds per-pair allocations to whole sessions. Publish actual counts and mark prior trial tasks. An empirical zero in three sets is not a proof of safety. |
| 8, R61 | **A prospective test of a model assumption.** `study_together.py:273–295,675–686` includes failed solos as zero and averages saved forecasts. Compare session-matched live data with the saved predictions. Treat live timings used afterwards only as diagnostics. Disjoint tasks still share five sessions. The pair interval at lines 693–707 cannot see a shared phase shift. For each of five sessions also average the live-minus-saved gaps across pairs and use a t interval over those five means (four degrees of freedom). For the proposed joint requirement take the larger of the two interval-inversion p-values before Holm, retaining the forecast floor (R68,116, `src/order_study/measures.py:189–205`). This is a robustness condition. If a common shift spans all sessions, neither interval detects it. Check coverage by simulation. P352–355 documents this vulnerability. Require immutable pre-run hashes and account for restart selection. |
| 9, R62 | **Valid only for the augmented simulator above.** Partition by baseline news, silent error with a refusal, and silent non-error with a refusal. A silent path with no refusal is unchanged only under the no-overhead, identical-observation assumption. Include all news even if a refusal precedes the baseline news. Weight by original stratum masses, never average the three samples equally. Report a paired signed difference and both switch directions with their coupling. |
| 11, R67,109–113 | **An approximate template sensitivity analysis.** Leaving out an entire template helps with task reuse. It does not establish a population sampling frame, cover independent live sampling automatically, or fix the single-grid problem. R67 itself reports 85% coverage in one scenario. Report separate conditional sampling uncertainty and leave-template-out ranges. `study_after_news.py:505–517` falls back to the pooled silent-damage fraction if a deletion removes its entire sample. This borrows the deleted data. Mark that replicate undefined and suppress the interval when a required positive-mass component is unestimable. If zero events occur, give a valid component bound even when the log interval cannot be formed (lines 519–533,546–569). |
| 21, R100 | **Valid as a comparison of matched simulated turns under T10.** `study_together.py:518–537` uses both orders, resuming the second agent if required. These turns share solo prefixes and also enter the forecast. Analyze a pair/session contrast with both directions grouped. Compare final correctness on all runs symmetrically. A marginal difference does not identify the number of individual outcomes caused by overlap. Label this as a replay-assisted reference, not two independent fresh live arms. |
| 22, R101 | **Secondary estimates need explicit denominators.** L1 gives equal weight to eligible pairs, then to successful combinations within pair (`study_after_news.py:455–473`). Its all-combination variant uses estimated products of solo success and includes more tasks (lines 588–598). For reweighted live rates the random weighted denominator can bias a small sample. If two equally sampled candidates have weights 3 and 1 and outcomes 0 and 1, a single self-normalized draw averages 1/2 instead of 1/4. Use known total weights and inverse selection probabilities or flag a ratio estimate. L2 cannot observe counterfactual solo success after news. `study_together.py:736–746` divides the observed silent rate by estimated fresh-solo success and drops zero denominators. This can exceed one. Report it as model-based with uncertainty from both samples, state exclusions and suppress unstable ratios. Keep the all-run rate primary. |

For an all-pairs population, distinguish “draw a pair, then condition each side on success” from “draw two task attempts, then condition the whole sample on success”. In the latter, pairs with high solo success get more weight. R89's equal-pair rule favours the first. For L1 name the finite set of tasks with at least one observed success and the exclusion of same-job pairs. Do not imply knowledge of tasks the model could succeed at with unlimited attempts.

## Exact checks and their limits

I enumerated finite cases using rational arithmetic (`runs/codex/exact.py:1–81`, output `runs/codex/exact.json:1–85`). No random simulation enters these results.

- **T5.** Both agents read and add 1 or 2. Four bit choices times six legal shuffles give 24 paths. Four shuffles per choice are silent. All first-news indicators and all silent endings agree.
- **T7.** The first bit controls both the increment and the write time. A reads at 0, writes at 2 or 5. B reads at 1 or 4 and writes two units later. Among eight equally likely inputs, only A writing at 2 before B reads at 4 produces news. Both computations give 1/4 news and 3/4 silent loss.
- **T10.** In each of two worlds enumerate a first bit, an interference bit and two four-valued draws, 64 possibilities. The second action has chance 1/2 normally, 3/4 after ordinary news and 1/4 after refusal. Fresh and correctly resumed joint distributions coincide for every outcome. Blindly keeping the original second action gives 1/2 in both changed branches.
- **Uncertainty.** The crossed and grid examples give the variances above. With three fair bits N, X, Y, take an error when X and Y are both one without news, or X is one with news. Then f = 1/8, w = c = 1/2 and p = 3/8. Two independent conditional draws give variance 1/32 for the combined estimate.

An additional enumeration in `runs/codex/extra.py:1–26` checks both private speeds with and without restart, the two alternative serial behaviours, every offset class of an alternating grid at four sample sizes, and the three couplings of fair bits (`runs/codex/extra.json:1–39`).

These calculations test examples. The general arguments are the inductions and probability identities above. Neither establishes the real server's assumptions, label quality, an empirical coverage guarantee or the truth of other theorems.

## Verdicts

- **T5 holds after the complete-shuffle correction.** The prefix statement is valid independently of completion.
- **T7 holds after the joint-clock and observable-event correction.** Product sampling estimates a fixed target. Strict damage needs additional serial continuations.
- **T10 holds after the occurrence-indexed, conditional reply-and-delay correction.** The unrestricted timing statement fails. Comparisons spanning turns or write checks require a declared joint experiment and dependence-aware inference.
