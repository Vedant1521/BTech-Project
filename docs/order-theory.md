# What single-agent runs say about agents that work at the same time

**Status, 31 December 2026: proved on paper by Claude Code and tested on random small worlds. Codex has read the proofs, and four statements said too much. They are [corrected here](#corrections-of-31-december). A person still has to check the proofs (step 5.3).**

This is the theory behind steps 4.28, 4.35, 4.36 and 5.3. It answers seven questions:

| Question | Answer | Statement |
| --- | --- | --- |
| Does DPOR save model requests if every reply is stored? | No, never. It saves tool calls | [T1](#t1-dpor-saves-no-model-requests) |
| What do runs of single agents say about the same agents together? | Everything, as long as nobody is told anything new | [T5](#t5-an-order-without-news-ends-as-the-replay-says) |
| Could a cleverer method read more out of them? | Not how the records end. Sometimes it can tell that no turn will explain the run | [T6](#t6-after-news-the-final-records-stay-open) |
| Do they also give the *chance* of an error? | Yes, a lower and an upper bound, for all pairs and groups at once | [T7](#t7-the-runs-alone-give-the-chances) |
| What if somebody is told something new? | Then the model is needed, but only from there on. The runs alone still serve as the beginning | [T10](#t10-ask-the-model-only-from-the-first-news-on) |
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

**The beginning of such an order** also ends in the same records as its replay, by the same steps. But then nobody has finished yet, so it says nothing about the result.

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

*Proof.* Draw the agents and the timing. Let `Rᵢ` be what agent `i` would do alone with the same draw. By T5 the real run and the replay agree step by step until the first news. So either both have news or neither does, and without news both end the same. Thus the event "no news and in `E`" happens in the real run exactly when it happens in the replay. Taking the average over the draws gives the claim, and the `Rᵢ` are independent because the agents are. ∎

**Three consequences**

1. **Few runs cover all pairs and groups.** With `n` runs alone per task, all `n²` combinations may be used for each pair, and their average is still right on average. So `N` tasks need `n·N` runs, not one for each of the `N(N−1)/2` pairs.
2. **Bounds.** For every kind of error *that the runs alone can recognise:* chance of the error without news ≤ chance of the error ≤ chance of the error without news + chance of news. Both ends come from runs alone.
   - **Damage is not of this kind.** It means final records that no turn leaves. In a turn, the second agent can be told something new, and then only the model knows how the turn ends. So for damage the runs alone give the upper end only: silent errors + news. The lower end is 0 until the turns have run.
   - *Example:* two agents look up a number, are told 0, and each sets it to 5. If they overlap without news, it ends at 5, and no turn with these replies explains that. In a turn, the second agent is told 5. If it then sets the number to 5 again, the turn leaves the same records, and nothing is damaged. If it sets it to 10, no turn leaves 5, and it is damage. The runs alone are the same in both cases.
3. **What A5 is for.** If two agents share their chance, the claim is wrong. Suppose each picks one of two shelves with the same coin. They always collide, but independent runs alone say half of the time. The tests contain this example.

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

**What this saves.** Choose a pair of tasks, their runs alone and a timing at random. Let `f` be the chance that the run has no news and ends in an error, `w` the chance of news, and `c` the chance of an error among the runs with news. The rate of errors over all pairs is

> `f + w·c`

- **`f` and `w` are free.** Replaying the runs alone gives them for all pairs (T7).
- **Only `c` needs the model.** Draw `n` runs with news and let the agents go on. With the share of errors among them in place of `c`, the formula is right on average.
- **Few runs are enough.** If the draws are independent, their part of the standard error is `w·√(c(1−c)/n)`. That is never more than `w/(2√n)`, so it is small if tasks seldom meet.
- **Whole runs of random pairs** say as much only if there are `p(1−p)/(w²·c(1−c))` times as many of them, where `p = f + w·c`.

For example, take the averages of [step 4.35](recorded-runs.md#1-how-often) for WorkBench, `f` = 0.01% and `w` = 0.55%, and suppose that 10% of the runs with news go wrong. Then 200 runs that go on say as much as about 47,000 whole ones, for the given recorded runs.

**What A7 is for.** Both examples are in the tests.

- **A number kept in mind.** An agent picks a number by a coin, keeps it in mind and uses it before and after the news. A model that is asked anew picks another number. So the run would contradict itself, which no live run does.
- **A slow day.** On half of all days each reply takes 1 second, on the others 3. Agent 1 looks up a number after its first reply and writes after its second one. Agent 2 needs no model and changes the number after 0.5 and after 3.5 seconds. So agent 1 is told something new, and its second reply is asked for anew. In a live run, both replies come from the same day: it looks and writes after 1 and 2 seconds, or after 3 and 6. Only on slow days does it undo the second change, with a chance of 1/2. If the second reply comes from another day than the run alone, 1 and 4 or 3 and 4 seconds are possible as well, and the chance is 3/4. **In the study, A7 is an assumption.** Rules 8 and 23 put both halves of a session on one machine, one right after the other, which makes it plausible. Only L2 tests it.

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
| T8a | The program's answer with a search over all turns of the real agents |
| T8 | Rings of two to five agents, and all their parts |
| T9 | Every order of two agents, with and without news. Also the examples of what gets past the check, and the program's own check |
| T10 | Exact chances of every possible run, for random models with two replies per request. Also the examples with a number kept in mind and with a slow day |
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
