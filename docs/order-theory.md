# What single-agent runs say about agents that work at the same time

**Status, 1 January 2027: proved on paper by Claude Code and tested on random small worlds. Codex has read the proofs of T1 to T10, and four statements said too much. They are [corrected here](#corrections-of-31-december). The [first-news lemma](#first-news), the [joint form of T10](#several-runs-at-once) and [T11](#t11-how-much-worse-is-overlapping-than-working-in-turn) are new, and nobody else has read them. A person still has to check all of them (step 5.3).**

This is the theory behind steps 4.28, 4.35, 4.36 and 5.3. It answers eight questions:

| Question | Answer | Statement |
| --- | --- | --- |
| Does DPOR save model requests if every reply is stored? | No, never. It saves tool calls | [T1](#t1-dpor-saves-no-model-requests) |
| What do runs of single agents say about the same agents together? | Everything, as long as nobody is told anything new | [T5](#t5-an-order-without-news-ends-as-the-replay-says) |
| Could a cleverer method read more out of them? | Not how the records end. Sometimes it can tell that no turn will explain the run | [T6](#t6-after-news-the-final-records-stay-open) |
| Do they also give the *chance* of an error? | Yes, a lower and an upper bound, for all pairs and groups at once | [T7](#t7-the-runs-alone-give-the-chances) |
| What if somebody is told something new? | Then the model is needed, but only from there on. The runs alone still serve as the beginning | [T10](#t10-ask-the-model-only-from-the-first-news-on) |
| Is overlapping worse than working in turn, and by how much? | The runs alone give a part of the answer, and turns after news the rest. The difference can be negative | [T11](#t11-how-much-worse-is-overlapping-than-working-in-turn) |
| Is it enough to test two agents at a time? | No. For every size there is a group that fails although every smaller part of it is fine | [T8](#t8-pairs-are-not-enough) |
| Can the tools stop such errors by checking each change? | For two agents yes, if they check everything the agent has been told. For three no | [T9](#t9-a-check-that-is-enough-for-two-agents) |

T2 to T4 are in the [updated plan](updated_plan.md#results-to-prove) and belong to our first idea.

## Setting

- **Records.** `s` stands for everything the tools can read or change. All agents start from the same records `s₀`.
- **Tools.** A call `c` on the records `s` gives a reply `r(s, c)` and new records `t(s, c)`.
- **Agents.** Agents are numbered 1 to `k`. The *history* of an agent is the list of tool replies it has been told so far. An agent is a function `aᵢ` that takes its history and gives its next call, or ■ if it has ended.
- **Requests.** `qᵢ(h)` stands for the model requests needed to find out what agent `i` does after the history `h`, beyond those for shorter parts of `h`. It can be empty, because one reply of the model may contain several calls.
- **Reply set.** Every request has one stored reply. So within a reply set each agent is a fixed function.
- **Order.** A list of agents, such as 1, 2, 2, 1. Each entry makes that agent's next call. An order is *complete* when every agent has ended.
- **Result.** What we compare at the end, worked out from the final records. In the study it leaves out wording.
- **Turn.** An order in which each agent finishes before the next one starts.

### Assumptions

| | Assumption | Where it can fail |
| --- | --- | --- |
| **A1** | Tools are deterministic, and a call runs as a whole | A tool that reads the clock, or a slow call that others can interrupt |
| **A2** | What an agent does depends only on its task and its history | Agents that see the clock, or that talk to each other outside the tools |
| **A3** | The log of a call names every record that decided its reply or its effect, and every record it changed | A tool with a hidden counter |
| **A4** | From any records, some call still changes the result | Tools that can only read |
| **A5** | The chance in one agent's replies does not depend on the other agents, and neither does the time a reply takes | A shared random seed, or a service that slows down when both agents ask |
| **A6** | The number of a new record is only a name to the agent. Told another number, it does the same with that number | An agent that stops because a number looks odd |
| **A7** | A reply of the model depends only on the request, and each one is a new draw **of the reply and of its time together.** This draw does not depend on earlier ones | A service that keeps hidden thoughts between requests, that gives an old reply again, or that is slow on one day and fast on the next |

- **A1 and A3 are tested** on the control pairs of the study (rule 3) and on every step of the exhaustive search, and nowhere else. If the logs of two runs share no written record, order must change nothing.
- **A2 holds for our agents by construction.** They get their task and the tool replies, and nothing else.
- **A6 and A7 matter only where the text says so.**

## T1: DPOR saves no model requests

**Lemma 1 (swapping).** Let `c` and `d` be neighbouring calls of different agents in an order, first `c` on the records `s`, then `d`. If neither call changed a record that the other one read or changed, then swapping them gives every agent the same replies and leaves the same records.

*Proof.* `t(s, c)` and `s` differ only in records that `c` changed, and `d` read none of them. By A3, `d` on `s` gives the same reply and the same changes as it did after `c`. In turn, `t(s, d)` and `s` differ only in records that `d` changed, and `c` read none of them. So `c` after `d` gives the same reply and the same changes as before. The two calls changed different records, so both orders leave the same records. Every agent has the same history as before the swap, so the rest of the order runs the same. ∎

This is why the logs of the calls that really ran are enough. We never have to guess what a call could have touched elsewhere.

**T1.** *Let a search follow at least one order from every class of orders that differ only by such swaps. With stored replies, it asks the model for exactly the same requests as a search that follows every complete order.*

*Proof.* The requests of an order are the union of `qᵢ(h)` over all agents `i` and all beginnings `h` of the history that agent `i` ends with. So they depend only on the final histories. Take any complete order. The search has followed an order of its class. By Lemma 1 both have the same final histories, so both need the same requests. Hence every request of the full search is asked. The other direction is clear, because the search only follows complete orders. ∎

- **What DPOR does save** is orders and tool calls. Without stored replies, every order asks the model again, and then fewer orders also mean fewer requests.
- **The same holds for every reduction that keeps the histories,** also with observers or certificates.
- **To save requests, a method must join orders in which an agent was told different things.** That was our first idea. It then has to argue that the agent does the same anyway.

## T5: An order without news ends as the replay says

Let `Rᵢ` be the recorded run of agent `i` alone: its calls `cᵢ₁, cᵢ₂, …` and the replies `rᵢ₁, rᵢ₂, …`, until it ended by itself.

To *replay* an order, run the recorded calls on the tools in this order and compare every reply with the recorded one. An order *has news* if some reply differs. It has none if every agent is told exactly what it was told alone.

**T5.** *Take an order of **all** recorded calls. If its replay has no news, then every agent does all that it did alone and then ends, it is told what it was told alone, and the records end as in the replay. This holds for all agents that agree with the recorded runs. No further model request is needed.*

*Proof.* We go through the order step by step and show that the real run and the replay agree. At the start they do. Suppose they agree up to some step, and agent `i` makes its `j`-th call next. It has been told `rᵢ₁, …, rᵢ,ⱼ₋₁`. Alone it made the call `cᵢⱼ` after these replies, so by A2 it makes the same call now. The records are the same, so by A1 the reply and the new records are the same as in the replay. After its last call, agent `i` has the history after which it ended alone, so it ends. ∎

**The beginning of such an order** also ends in the same records as its replay, by the same steps. But then at least one agent has not finished yet, so it says nothing about the result.

**Example.** Two agents each add to a stock of 10. Alone, one is told 10 and writes 15, the other is told 10 and writes 17. If both look before either of them writes, both are told 10, as when they were alone. So the record ends at 15 or 17, one addition is lost, and we know it without asking the model again.

**New numbers.** A new record may get another number than alone, because the other agent made one first. The agent's next request then contains another number, so it is a new request. Under A6 the statement still holds for the *chances* in T7, but not for a single reply set. We call an order *exact* if every reply is the same to the letter, and report both kinds.

## T6: After news, the final records stay open

**T6.** *Let some agent be told something new in the first steps of an order. Then there are two worlds that both agree with all recorded runs, but in which runs with these first steps end in different results.*

*Proof.* Let `i` be the first agent that is told something new, and let `h` be its history after that. Up to there the recorded runs decide everything, by T5. But no recorded run says what `i` does after `h`, because `h` differs from what `i` was told alone. Now let the other agents go on until they have ended, whatever they do. The records are then `s*`. In the first world, `i` ends after `h`. The result is that of `s*`. In the second world, `i` makes a call after `h` that changes the result of `s*`, which exists by A4, and then ends. Both worlds agree with every recorded run and differ in the result. ∎

So the orders without news are exactly those whose final records the recorded runs can foretell. A method that claims more either assumes something about the agent or asks the model.

**What T6 does not say** (added on 29 December, after a [second opinion](response-to-independent-review.md#t6-nothing-else-can-be-foretold))

- **It is about the final records, not about every verdict.** Agent 1 looks at `x`, sets `z` and looks at `y`. Agent 2 looks at `z`, then sets `x` and `y`. In the order 1, 2, 2, 2, 1, 1, agent 1 is told something new at the end. Nobody knows what it does next, but already now no turn explains the run.
- **The agent must still be able to act.** If it has used up its replies, its run is over, and the end is known.
- **The model must be asked again.** A model can send several calls in one message. If the news answers the first of them, the recorded run does tell the next ones. T6 then holds from the agent's next reply on.

**Corollary (what a complete test must ask).** *Take a method that asks only about histories it has reached. If it is always right about how every order ends, it asks for `qᵢ(h)` for every history `h` that some order reaches.* If it leaves out one, it cannot have reached anything after it. So the same construction gives two worlds that agree with everything it has asked. A search that follows orders and asks only when it needs a reply asks for nothing else. So it needs the fewest requests possible, with or without DPOR.

## T7: The runs alone give the chances

A model draws its replies at random. So one recorded run is one draw, and we want the chance of an error.

Let each agent's function be drawn at random, independently of the others (A5). Let the timing decide who acts next, from random reply times that belong to each agent and from what has happened so far. Let `E` be any set of results that count as errors. It may depend on the runs alone.

**T7.** *The chance that an overlapping run has no news and ends in `E` equals the average, over independent runs alone and over the timing, of how often the replay has no news and ends in `E`.*

*Proof.* Draw the agents and the timing. Let `Rᵢ` be what agent `i` would do alone with the same draw. By the [lemma below](#first-news) either both the real run and the replay have news or neither does, and without news both end the same (T5). Thus the event "no news and in `E`" happens in the real run exactly when it happens in the replay. Taking the average over the draws gives the claim, and the `Rᵢ` are independent because the agents are. ∎

**Three consequences**

1. **Few runs cover all pairs and groups.** With `n` runs alone per task, all `n²` combinations may be used for each pair, and their average is still right on average. So `N` tasks need `n·N` runs, not one for each of the `N(N−1)/2` pairs.
2. **Bounds.** For every kind of error *that the runs alone can recognise:* chance of the error without news ≤ chance of the error ≤ chance of the error without news + chance of news. Both ends come from runs alone.
   - **Damage is not of this kind.** It means final records that no turn leaves. In a turn, the second agent can be told something new, and then only the model knows how the turn ends. So for damage the runs alone give the upper end only: silent errors + news. The lower end is 0 until the turns have run.
   - *Example:* two agents look up a number, are told 0, and each sets it to 5. If they overlap without news, it ends at 5, and no turn with these replies explains that. In a turn, the second agent is told 5. If it then sets the number to 5 again, the turn leaves the same records, and nothing is damaged. If it sets it to 10, no turn leaves 5, and it is damage. The runs alone are the same in both cases.
3. **What A5 is for.** If two agents share their chance, the claim is wrong. Suppose each picks one of two shelves with the same coin. They always collide, but independent runs alone say half of the time. The tests contain this example.

### First news

*Added on 1 January 2027. The proof of T7 used this without saying it.* T5 speaks of complete orders without news. T7 also needs to know that a real run with news is recognised by the replay, although the two go apart afterwards.

**Lemma (first news).** *Fix the replies and times of both agents, and one rule for who acts next, which may use the times and what has happened so far. Then the real run and the replay of the two runs alone make the same calls at the same times and get the same replies, up to and including the first call whose reply differs from the run alone. So either both have news, at the same call, or neither has.*

*Proof.* Suppose that all calls so far were the same in both, at the same times, and nobody has had news. Then the records are the same, and each agent has been told what it was told alone. So its next call in the real run, and the time of this call, are those of its run alone (A2), which are the ones that the replay makes. The rule sees the same past and picks the same agent, also in a tie. By A1 the call gets the same reply in both. If this reply differs from the run alone, it is the first news in both. If not, the assumption holds for one call more. ∎

After this call the lemma says nothing, and by T6 nothing can be said.

**T7 with successful runs only.** *Let `n` independent runs alone of each task be given, and use only those that did their task. If both tasks have at least one, the average over all combinations of these runs is right on average for the chance of T7,* given that both runs do their task.

*Proof.* Fix which runs did their task. These are independent draws from the runs that do, and those of one task are independent of those of the other. So each combination has the right average, and so has their mean, although combinations that share a run depend on each other. ∎

- **The list of pairs stays selected.** Tasks that never succeeded are missing, so a rate over "all pairs" means all pairs of tasks that the model has done at least once. Every such number has to say so.
- **Combinations are not independent runs.** Four runs of each task give sixteen combinations, but far fewer witnesses.

## When does no turn explain a result?

A turn *explains* an order if every agent is told the same in both and the results are the same. If no turn explains an order, the agents have done something together that they could not have done one after the other. Databases call this *not view-serialisable*, except that they compare which write a read has seen, and we compare what the agent was told.

**T8a.** *An order without news is explained if and only if some turn without news gives the same result.*

*Proof.* In an order without news every agent is told what it was told alone. A turn that explains it must tell every agent the same, so it has no news either. The rest is the definition. ∎

- **So the runs alone decide this too.** Turns with news are not needed, although we do not know how they end.
- **It is a statement about the order, not yet about harm.** Two agents may overlook each other and still leave records that everybody would accept. So we also use the benchmarks' own checks.
- **The example again.** In both turns the second agent would have been told the new stock. Neither turn is free of news, so nothing explains 15 or 17.

## T8: Pairs are not enough

**T8.** *For every `n ≥ 2` there are `n` agents and an order of all of them that no turn explains, although every order without news of any smaller part of the group is explained.*

*Proof.* Take `n` records that all hold 0, arranged in a ring. Agent `i` looks at record `i` and then writes 1 to record `i+1`. The last agent writes to the first record. Let all agents look before anyone writes. Everybody is told 0, as alone, so there is no news, and all records end at 1. In a turn without news, agent `i+1` must look at record `i+1` before agent `i` writes to it, so agent `i+1` must come before agent `i`. Around the ring that is impossible. So no turn explains the result.

Now leave out some agents. The ring is broken, so the remaining agents can be sorted such that each comes before the one that writes to its record. This turn has no news, and it writes 1 to the same records. Every order without news of these agents ends with 1 in exactly the records they write. So this turn explains them all. ∎

- **For databases this is a well-known cycle.** What we add is the question of how often it happens to agents with ordinary tasks. Step 4.35 measures it.
- **DPOR is what makes groups affordable.** The recorded calls are a small program of their own, in which an agent stops as soon as it is told something new. Lemma 1 holds for this program. So DPOR finds every result that some order without news can have, and it asks the model nothing. That our DPOR search really is complete for tool calls has its own proof, in [dpor-for-tool-calls.md](dpor-for-tool-calls.md).

## T9: A check that is enough for two agents

Our two [write checks](write-checks.md) look only at the record that is about to change, or at the calendar. So they miss a change that was *based* on something outdated. Suppose one agent looks at A and then writes to B, and the other looks at B and then writes to A. If both look first, each works with an old number, and neither check notices.

A stronger check looks at everything the agent has been told:

**The check of all looks.** *Before a call that can change something, the tools compare what has happened so far with another order of the same calls: first all calls of the other agents, then all calls of this agent. They refuse the call if somebody would have been told something else, or if the records would not be as they are now.*

In other words: would it be the same if this agent had started only now? The tools must know which calls can change something. A call that writes a value which is already there counts too.

**T9.** *Take an order of two agents in which this check refuses nothing. Let agent 2 be the one that makes the last call that can change something. If agent 1 is told nothing new after that call, then the turn "agent 1, agent 2" explains the order.*

*Proof.* Let `c` be that last call. If there is none, the records never change, and both turns explain the order. Otherwise the check let `c` through. So if we make all earlier calls of agent 1 first and then those of agent 2, both are told what they were really told, and the records are the same as they really were before `c`. Agent 1 comes first there, so up to `c` it was told what it is told alone. By assumption this is also true afterwards. So by A2 agent 1 does the same in the turn as it did in the order. Its calls after `c` can only look. So in the turn, agent 2 starts from the same records as in the comparison, is told the same up to `c`, and makes `c` on the same records. By A1 the reply and the new records are the same too. After `c` both agents only look. Agent 2 sees the same records in the turn as in the order, so it is told the same and ends the same way. ∎

**Consequence.** Without news, everybody is told what it was told alone. So in such an order of two agents the check lets no error through. It costs refusals that were not needed: the agent that is refused could sometimes simply have come first. Step 4.35 measures how often.

**Where it ends**

- **Three agents can get past it.** The first is told the old `y` and sets `x`. The second is told the old `z`, sets `y`, and later looks at `x`. The third sets `z` and takes back the change of `x` just before that last look. Every change was up to date when it was made. But the first must come before the second and the second before the third, and then the second would have seen the change of `x`.
- **A late look can get past it.** If agent 1 is told something new after `c`, it is too late to refuse anything. That agent may still say something wrong in its last message.
- **It can refuse an agent that did nothing wrong.** One agent changes `x` and `y`, and in between another one looks at both. The change of `y` is refused, because the other agent has seen half of the work.

Databases avoid all three problems. They hide the changes of a transaction until it is complete, and then check once ([Kung and Robinson, 1981](https://doi.org/10.1145/319566.319567)). That needs tools with transactions. [TMerge](https://arxiv.org/abs/2612.14219) brings the idea to agents by running each one on a copy.

## T10: Ask the model only from the first news on

T7 gives the chance of an error without news for all pairs, and by T6 the runs alone cannot say how the others end. So the model is needed only for what follows after news. Can an agent simply go on from its recorded run?

**Agents that go on.** Record one run alone of each agent. As long as an agent has been told the same as alone, it repeats its recorded replies. Every other request goes to the model.

**T10.** *Assume A1, A2, A5 and A7. Then agents that go on behave like agents that ask the model for every reply. Whatever we read off their runs has the same distribution, for every order and timing.*

*Proof.* Take one agent, and imagine that the model's reply to each of its possible requests has already been drawn. By A7 these draws are independent of each other. The run alone makes some of the requests, its *path*. The first one is fixed, and each reply decides the next one. So to know the path and its replies is to know the replies to these requests and nothing about any other. Given that, all other replies are still independent draws. Agents that go on replace exactly these other replies by new draws. This changes nothing about their distribution, whatever the path was, and so nothing at all. By A7 each reply is drawn together with its time, so the times are covered, too. By A5 the same holds for all agents together. Everything else follows from the replies and their times by A1 and A2. ∎

An agent that has been told nothing new makes the same request as alone (A2). So nothing is asked before the first news.

**T10 speaks of one run, not of repeats** (corrected on 29 December). It used to say "and for several of them together". That is only true if one set of replies serves several orders. Two runs that go on from the *same* recorded run are not independent, because they share its beginning. Say the first reply is a fair coin. Two live runs then agree on it half of the time, and two runs from one recorded run always do. So the average over such runs is right, but a margin of error that treats them as independent only holds *for the given recorded runs*. [Copula](https://arxiv.org/abs/2612.00629) makes the same point about shared replies.

### Several runs at once

*Added on 1 January 2027.* Damage compares an overlapping run with both turns, and the checks are judged by the same run with and without them. So we need T10 for several runs *together*, and the proof gives that:

**T10, joint form.** *Imagine a table with one independent draw (a reply and its time) for every agent and every history that it could have. The overlap, both turns and the run with checks are all read from this table. Keep the entries on the path of either run alone, and draw all others anew. Then the new table has the same distribution as the old one. So everything that is read from it has, too, also statements that compare several of these runs.*

*Proof.* The entries on the paths are found one after the other, and which one comes next depends only on those before it. So the paths and their entries say nothing about any entry that is not on them. Given them, all others are still independent draws, and new draws replace them without changing the distribution. A run is a function of the table (A1, A2), and so is any comparison of runs. ∎

- **One table is essential.** If the overlap and a turn give an agent the same history, they must also give it the same reply. With a table for each order, every single rate would still be right, but not damage. In the smallest example, damage goes from 0 to 1/8.
- **For the excess it does not matter** ([T11](#t11-how-much-worse-is-overlapping-than-working-in-turn), part 1).
- **The program keeps such a table.** Everything after a run alone gets a set of replies that belongs to one draw, and in it one reply per complete history. The stages `continue`, `checks` and `excess` use the same set for the same draw ([tests](../tests/test_study_excess.py)).

**What this saves.** Choose a pair of tasks, their runs alone and a timing at random. Let `f` be the chance that the run has no news and ends in an error, `w` the chance of news, and `c` the chance of an error among the runs with news. The rate of errors over all pairs is

> `f + w·c`

- **`f` and `w` are free.** Replaying the runs alone gives them for all pairs (T7).
- **Only `c` needs the model.** Draw `n` runs with news and let the agents go on. With the share of errors among them in place of `c`, the formula is right on average.
- **Few runs are enough.** If the draws are independent, their part of the standard error is `w·√(c(1−c)/n)`. That is never more than `w/(2√n)`, so it is small if tasks seldom meet.
- **Whole runs of random pairs** say as much only if there are `p(1−p)/(w²·c(1−c))` times as many of them, where `p = f + w·c`.

For example, take the averages of [step 4.35](recorded-runs.md#1-how-often) for WorkBench, `f` = 0.01% and `w` = 0.55%, and suppose that 10% of the runs with news go wrong. Then 200 runs that go on say as much as about 47,000 whole ones, for the given recorded runs.

**What A7 is for.** Both examples are in the tests.

- **A number kept in mind.** An agent picks a number by a coin, keeps it in mind and uses it before and after the news. A model that is asked anew picks another number. So the run would contradict itself, which no live run does.
- **A slow day.** On half of all days each reply takes 1 second, on the others 3. Agent 1 looks up a number after its first reply and writes after its second one. Agent 2 needs no model and changes the number after 0.5 and after 3.5 seconds. So agent 1 is told something new, and its second reply is asked for anew. In a live run, both replies come from the same day: it looks and writes after 1 and 2 seconds, or after 3 and 6. Only on slow days does it undo the second change, with a chance of 1/2. If the second reply comes from another day than the run alone, 1 and 4 or 3 and 4 seconds are possible as well, and the chance is 3/4. **In the study, A7 is an assumption.** Rules 8 and 23 put both halves of a session on one machine, one right after the other, which makes it plausible. L2 tests it only for runs *without* news. (Until 1 January this page said that L2 tests it.)

**How the study checks A7 after news** (rule 28 of the [draft](order-study-rules-draft.md#added-on-1-january)). Take a live overlapping run in which somebody is told something new. Let both agents do the same once more up to their first news, at the same moments, and ask the model anew from there on. *If A7 holds, the second try is a second draw from the same distribution.* The reason is the proof of T10: what an agent did before its news says nothing about its replies to requests that it had not made yet, and these are new draws both times. So for any way to judge a run, "wrong the first time, right the second time" is as likely as the other way round, and the average difference is 0. This needs that chance, and not the result, picks the runs that are repeated.

- **If the difference is clearly not 0, A7 is wrong after news,** for the replies or for their times.
- **If it is near 0, A7 is not proven.** 300 runs miss small differences, and two mistakes can cancel out.
- **Why the times can differ:** in a live run the server still remembers the talk so far. When an agent goes on from a stored run, the server has to read all of it again. **But the times hardly matter here:** in four recorded models the other agent still acts in only 0 to 39 of 1,000 runs once somebody goes on after news ([count](../runs/order-study-sizing/checks-after-news.json)).

## T11: How much worse is overlapping than working in turn?

*Added on 1 January 2027, for question L1b of the [draft rules](order-study-rules-draft.md).* Damage says that a run left wrong records which no turn of the same agents leaves. It does not say that turns are better. For that, the same agents must also be judged in turn.

**Setting.** Two tasks `a` and `b`, one agent each. Draw the replies of both agents and the timing once. They then fix three runs: `X`, in which both overlap, and the two turns `Y₁` (first `a`, then `b`) and `Y₂` (first `b`, then `a`). `W` is 1 if the pair judge says that the final records of a run are wrong, and 0 otherwise. It counts every wrong end: without news, after news, and also if a turn leaves the same records.

**The excess** of a pair is

> `Δ = P(W(X) = 1) − ½·P(W(Y₁) = 1) − ½·P(W(Y₂) = 1)`

and the excess of a benchmark is the average of `Δ` over its pairs of tasks. Both turns count a half, because which task is called "first" only comes from its place in the benchmark. The program also reports the two turns one by one.

**T11.** *Assume A1, A2, A5 and A7.*

1. *`Δ` depends only on how each of the three kinds of runs ends by itself. It does not matter whether they share replies.*
2. *Let `Δ₀` be the same difference, but with only those of the three runs counted that have no news. Runs alone give its average exactly. The rest, `Δ − Δ₀`, only needs the model in runs with news. Drawing combinations in proportion to how often they count, and letting them go on, gives it right on average.*
3. *If the runs alone of `a` and `b` share no written record, their combination adds 0 to `Δ`.*
4. *If both turns are right, an overlapping run is wrong only if it does damage. So `Δ ≤ P(damage) + ½·P(X and exactly one turn are wrong)`.*

*Proof.* (1) The average of a sum is the sum of the averages, also for quantities that depend on each other. So `Δ` is the average of `W(X) − ½W(Y₁) − ½W(Y₂)`, whatever the three have in common. (2) By T5 the runs alone decide for each of the three orders whether it has news, and how it ends without news. This holds step by step for the drawn agents, so it holds on average over combinations of independent runs alone, as in T7. What is left are the ends of runs with news. By T10 agents that go on have the same distribution as live ones in every single order, and by (1) nothing else matters. A combination is drawn with a chance proportional to its share in the average over pairs. So the average over the draws, times the sum of these shares, has the right mean. (3) If neither run changed a record that the other one read or changed, swapping neighbouring calls turns any order into any other without changing a reply or a final record (Lemma 1). So there is no news and all three runs end alike. (4) `W` is a function of the final records. If `X` is wrong and both turns are right, its records differ from those of both turns, which is what damage means. In all other cases `W(X) − ½W(Y₁) − ½W(Y₂)` is at most ½, and it is positive only if `X` and exactly one turn are wrong. ∎

**Neither number replaces the other.**

- *Damage without an excess.* Agent B slips in 10% of the runs in which both overlap, in 20% of the turns in which A goes first, and never if it goes first itself. All slips leave the same wrong record. Then 10% of the overlapping runs and on average 10% of the turns are wrong, so `Δ = 0`. But 8% of the runs do damage: B slips there (10%), and neither turn of the same draw ends the same (80%). (The example is Codex's.)
- *An excess without damage.* A misreads the news if B went first, and so it always ends wrong in that turn. When both overlap, it gets the same news and ends the same way. Then `Δ = ½`, and there is no damage, because a turn leaves the same records.

**`Δ` is a net number.** For any way to draw the three runs together, let `Y` be one of the two turns, picked by a coin. Then `Δ = P(only X is wrong) − P(only Y is wrong)`. So overlap can spoil some runs and save others. The two shares depend on what the three runs have in common, and no experiment can see that, because nobody can run the same live agents twice. Only `Δ` is safe. The program prints both shares for its own draws, in which the same history gets the same reply.

### Which runs count: all, or only agents that can do their task?

Damage is counted among combinations in which both agents did their task alone. For `Δ` this condition has a side effect. An agent's run alone is also its part of a turn, up to the first news. So the condition removes bad luck *before* the news from all three runs, but not *after* it. Then the way of working that brings more news looks worse, even if news does no harm:

**Lemma 2.** *Let every request of an agent for its last step be answered wrongly with the chance `e`, whatever it was told, and let the records be wrong exactly if some agent did so. Suppose that at most one agent of a run is told news, and only before its last step. Over all runs, `Δ = 0`. Among the runs in which both agents did their task alone,*

> `Δ = e·(n(X) − ½·n(Y₁) − ½·n(Y₂))`

*where `n` is the chance of news in each kind of run.*

*Proof.* Over all runs, every one of the three runs is wrong with the chance `1 − (1−e)²`, because two last steps are asked for and each fails with the chance `e`. Now suppose that both agents did their task alone. An agent without news makes the same last request as alone, and this one was answered well. An agent with news makes another request, which is a new draw (A7) and fails with the chance `e`. So a run is wrong with the chance `e` if it has news, and never otherwise. ∎

With agents that slip in one of ten steps, and news in half of the overlapping runs but in all turns of one order and none of the other, this is 0. With news in *all* overlapping runs it is +5 points, although overlapping changes nothing about how well the agents work. So the main number counts all runs. Two others stand next to it:

| | What it answers | What it needs |
| --- | --- | --- |
| **All runs** (main) | What changes for somebody who lets agents overlap instead of working in turn? | A1, A2, A5, A7. Nothing about shared replies |
| **Tasks that the model can do** | The same, but each pair counts `p(a)·p(b)`, the chance that the model does both tasks alone. So hopeless tasks count little | At least two runs alone per task, see below |
| **Both did their task alone** | What does overlapping cost agents that can do their tasks? It has the same denominator as damage | Also that the three runs share the replies before the news. Read it together with how often each kind of run has news |

**How the second one avoids the trap.** It never asks whether *this* run alone was good. For a combination of run `i` of `a` and run `j` of `b`, the weight is the share of good runs among the *other* runs of `a`, times the same for `b`. These runs are independent of `i` and `j`. So the average of weight times difference is `p(a)·p(b)·Δ(a, b)`, with the `Δ` of all runs of this pair, and slips that are equally likely everywhere cancel out again. With a single run alone per task this is impossible, so for published runs there is no such number.

### How sure is the estimate?

- **Shared runs alone.** All pairs with the task `a` use the same few runs alone of `a`, and so do the overlapping runs and the turns. So these numbers depend on each other. The interval leaves out one template of tasks at a time, *in all three kinds of runs at once*. What they have in common then moves both sides together, and is not counted as noise.
- **The interval has two signs.** For damage we use a scale of logarithms, because a rate cannot be negative. `Δ` can, so its interval is the plain one around the estimate.
- **There are two intervals.** The one over templates speaks about other tasks of this kind. The other one speaks about exactly these tasks. It leaves out one *run alone* at a time, and adds what is left to chance in the draws. The first one is never shorter than the second.
- **What the draws add.** Let `N` be the share of combinations with news and `σ` the standard deviation of `W(X) − ½W(Y₁) − ½W(Y₂)` among them, counting only ends after news. Then `n` independent draws add `N·σ/√n` to the standard error. How large that is next to the templates is worked out in the [sizing](order-study-rules-draft.md#added-on-1-january).

## What the statements do not say

- **Nothing about agents that were told something new.** They may adapt well or badly. Only a live run can tell, and T10 makes it short. In our [live pilot](live-pilot-protocol.md) such orders made up 11 to 12% of the damaged runs in the risky pairs.
- **Nothing about harm.** T8a says that agents overlooked each other, not that somebody minds.
- **Nothing about how likely an order is in practice.** That depends on the timing, so the study tries several.
- **Nothing about tools that ask back or wait.** A lock changes which orders are possible. The setting would need calls that can block.

## Corrections of 31 December

[Codex checked the proofs](codex-on-open-decisions.md), and [I agree with its four objections](response-to-codex-decisions.md#the-proofs). No proof was wrong in its steps, but four statements promised more than their proofs show:

| Statement | It said | Now |
| --- | --- | --- |
| T5 | Every order without news is complete | Only an order of all recorded calls is |
| T7, bounds | For every kind of error | Only for errors that the runs alone can recognise. For damage they give no lower end |
| A7 and T10 | About the replies only | About replies and their times |
| A1 and A3 | Tested on every pair | Tested on control pairs and in the exhaustive search |

One number changes its meaning. The rate of silent errors from recorded runs (step 4.35) is a lower limit for *errors that no turn with the same replies explains*, not for damage.

## Tests

[test_order_theory.py](../tests/test_order_theory.py) checks each statement on random small worlds against a search that is written separately and tries every order one by one:

| Statement | What is compared |
| --- | --- |
| Lemma 1 | Every possible swap in every order: replies and final records before and after |
| T1 | The requests of one random order per class, and of our DPOR explorer, with those of all orders |
| T5 | Every order without news: the replay with the real agents, also for every beginning of the order |
| T6 | Every order with news: two agents are built that agree with the records and end differently |
| T6, corollary | Every reachable history is left out once, and again two agents are built |
| T7 | Exact chances as fractions, over all draws and timings. Also the example with a shared coin, and two worlds with the same runs alone but another chance of damage |
| First news, T7 with successful runs, T10 in its joint form | [A third program](../tests/test_joint_theory.py) that uses none of our code: 600, 150 and 300 random worlds with times, every draw, exact fractions. Also the example with a table for each order |
| T8a | The program's answer with a search over all turns of the real agents |
| T8 | Rings of two to five agents, and all their parts |
| T9 | Every order of two agents, with and without news. Also the examples of what gets past the check, and the program's own check |
| T10 | Exact chances of every possible run, for random models with two replies per request. Also the examples with a number kept in mind and with a slow day |
| T11 | Exact chances as fractions, for random models with two choices per request, counted by a [second program](../tests/test_study_excess.py) that follows all three orders for every choice. Also both examples, Lemma 2, the weights from other runs, a turn that is wrong without news, and overlapping that is better than a turn |
| DPOR on groups | All results without news of random groups of three |

A test on small worlds cannot prove a statement. It can show that the proof has overlooked something, or that the code does not do what the statement says.

## Related results

- **Runs recorded alone** have been used for programs before: [ACIDRain](https://doi.org/10.1145/3035918.3064037) looks for possible clashes in the log of a web shop, and [Snowboard](https://doi.org/10.1145/3477132.3483549) picks pairs of kernel tests that touch the same memory and then runs them together.
- **Predictive analysis of threads** works out other schedules from one observed run. [Maximal causal models](https://doi.org/10.1007/978-3-642-35632-2_16) (Șerbănuță, Chen and Roșu, 2012) show which schedules every program that produced the run can also produce. T5 and T6 are the same kind of statement for agents. The differences: our runs were recorded one agent at a time and never together, the agents are random, and so the statement also covers chances.
- **View-serialisability** goes back to Yannakakis (1984) and Papadimitriou (1979). [IsoPredict](https://arxiv.org/abs/2404.04621) and [Augur](https://arxiv.org/abs/2609.05288) predict violations of it from an observed run of a database application.
- **Checks before each write.** [S-Bus](https://arxiv.org/abs/2605.17076) rebuilds from the traffic what an agent has read and checks it when the agent writes. T9 says what such a check can guarantee if the tools have no transactions.
- **Repeating stored replies** while the agent's input is unchanged is what [TMerge](https://arxiv.org/abs/2612.14219) does to merge the work of several agents. T5 uses the same principle for all orders, and says what follows for the chances.
- **Going on from a recorded run** is common. TMerge does it when it merges work, and [DIVERT](https://arxiv.org/abs/2604.21480) and [Chronicle](https://arxiv.org/abs/2609.20625) start test runs from a stored point. Adding a part that is known exactly to a part that is drawn is stratified sampling. We have not found the two combined into a rate over all pairs, as in T10.
- **DPOR** with optimal reduction follows [Abdulla and others](https://doi.org/10.1145/3073408). The claim about requests in T1 is ours, as far as our searches show.
