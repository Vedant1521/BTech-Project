# When is DPOR complete for agents that call tools?

**Status, 25 December 2026: proved on paper by Claude Code and tested on random agents. A person has to check the proofs.** This is step 2.13. It closes the gap that the correction in [soundness-theorem.md](soundness-theorem.md#correction--24-december-2026) left open, for the kind of agents that the order study uses.

| Question | Answer |
| --- | --- |
| Is a textbook DPOR search complete for tool calls? | **Not always.** Its proof needs conflicts that last, and a tool call can break that. We have a small example in which textbook Source-DPOR misses a result |
| What helps? | Remember every pair of calls that was ever seen to conflict, and let it conflict from then on. If a search has already treated the pair as unrelated, search again |
| Is the search complete then? | **Yes**, for agents that make one call at a time and cannot block each other ([Theorem 2](#theorem-2-the-search-checks-itself)) |
| Does this cover our explorer? | Four of its modes. The program refuses everything else |

## The problem

DPOR leaves out orders that only swap neighbouring steps without a conflict. The usual proof also needs this: if two steps conflict right after one another, they still do if an unrelated third step comes in between. [Abdulla and others](https://doi.org/10.1145/2535838.2535845) list it as property 7 of a valid happens-before relation and call it the only one that is not obvious.

It holds if a step reads or writes one place, as in a thread. **A tool call runs as a whole and can touch several records. What it finds in the first one can decide which others it touches.** For example:

| Agent | Its only call |
| --- | --- |
| Look | Reads the flag. If it is not set, also reads the stock |
| Flag | Sets the flag |
| Stock | Changes the stock |
| Other | Has nothing to do with them |

- *Stock, Look*: they conflict, because Look reads the new stock.
- *Stock, Flag, Look*: Stock and Look no longer conflict, because Look stops at the flag. But Stock and Flag have nothing in common.

So an unrelated step has made a conflict disappear. If the four agents are numbered in the order Look, Other, Flag, Stock, then our Source-DPOR mode never tries an order in which Look finds no flag and the new stock. Real tools look like this. In τ²-bench, a call first reads the order and then the products that it finds in it.

## The remedy

The search keeps a list of pairs of steps:

1. If two steps of different agents touch the same record in the order at hand, and at least one of them writes it, add the pair to the list.
2. Two steps on the list count as conflicting everywhere, whatever they touch this time.
3. If a pair is added that this search has treated as unrelated before, search again and keep the list. Otherwise stop.

This ends, because the list only grows and there are finitely many pairs. The last search has treated every pair as the final list says. Otherwise it would have been repeated. The code is [lasting.py](../src/dpor_explorer/lasting.py).

## Setting

The words are those of [order-theory.md](order-theory.md#setting). We need its assumptions A1 to A3 and two more:

- **One call at a time.** After each reply, an agent makes its next call or ends. No other agent can stop it from making that call. It makes at most `m` calls, whatever it is told.
- **A call decides by what it has read.** It reads records one after the other. Which one it reads next, what it writes and what it replies depends only on the call and on the values read so far. This is A3, said more exactly.

A *step* is an agent with its history, so it stands for one particular call.

`D` is a fixed list of pairs of steps. From here on, two steps **conflict** if they belong to the same agent or if the pair is in `D`. So whether two steps conflict does not depend on the state. For a sequence of steps `x`:

- `x ~ y`: `y` comes from `x` by swapping neighbours that do not conflict.
- `x ⊑ y`: some `z` exists with `x z ~ y`.
- `e → f` in `x`: `e` comes before `f` and they conflict, or a chain of such pairs leads from `e` to `f`. If `x ~ y`, then `→` is the same in both.
- A *first step* of `x` is one without a predecessor under `→` in `x`. Swaps can move it to the front.

A *world* says what each step is told, depending on the steps before it. It **respects `D`** if swapping neighbours that do not conflict never changes what any step is told. The real tools are a world. We do not know yet whether they respect our list.

## The search

A *node* is a point that the search has reached by some sequence of steps `E`. Each node has a set of *sleeping* steps, which it never runs. At the start, this set is empty. When the search leaves a node for good, the steps that it ran there are *done*. The search follows three rules:

1. **Go on.** If some possible step is not asleep, run at least one.
2. **Sleep.** After running `b` at a node, these steps sleep at the new node: all that were asleep or done at the old one and do not conflict with `b`.
3. **Races.** Suppose that the search runs `b` at the node `E`, then `y`, then `e`. Let `b` and `e` belong to different agents and conflict, with no step of `y` between them under `→`. Take the steps of `y` that do not come after `b` under `→`, followed by `e`, and call them `v`. When the search leaves the node `E` for good, some first step of `v` is done or asleep there.

A step that is done or asleep at a node is called *over* there.

## Theorem 1: the three rules are enough

**Theorem 1.** *In a world that respects `D`, a search that follows the three rules visits, for every complete order `x`, an order `y ~ x`. So it finds everything that the agents can be told.*

We prove more:

**Claim.** *Let `x` be any sequence that can follow the node `E`, such that no first step of `x` sleeps at `E`. Then the search visits a node `E y` with `x ⊑ y`.*

At the start no step sleeps, and after a complete order no step can follow, so `x ⊑ y` means `x ~ y`. This gives the theorem.

*Proof of the claim.* By induction on the greatest number of steps that can still follow `E`. If `x` is empty, take `y` empty. Otherwise `x` has a first step, and it is possible at `E` and not asleep. So by rule 1, some step is done at `E`.

Call a step `b` that is done at `E` *free* if it can be moved to the front of `x`: either `x` contains `b` as a first step, or `x` contains no step that conflicts with `b`. If the agent of `b` acts in `x` at all, then `b` is its first step there, because `b` is what this agent does next at `E`.

**Case 1: some done step is free.** Let `b` be the one that was run earliest. Let `x'` be `x` without `b`. Then `x ⊑ b x'`. We use the claim at the node `E b` for `x'`. For this, no first step `q` of `x'` may sleep at `E b`. Suppose one does. Then `q` does not conflict with `b`, so `q` is also a first step of `x`. By rule 2, `q` was asleep at `E` or done there before `b`. The first is excluded by the assumption on `x`. In the second case `q` would be free and earlier than `b`. Both are impossible. So the search visits a node `E b y'` with `x' ⊑ y'`, and `x ⊑ b x' ⊑ b y'`.

**Case 2: no done step is free.** We show that this cannot happen. For every done step `b`, let `e(b)` be the earliest step of `x` that conflicts with `b` and is not `b` itself, and let `x(b)` be the part of `x` before it. Since `b` is not free, `e(b)` exists, belongs to another agent, and `b` is not in `x(b)`. Choose the done step `b` with the longest `x(b)`, and write `e` for `e(b)` and `w` for `x(b) e`.

*The search visits a node `E b y'` with `w ⊑ y'`.* The steps `w` can follow `E b`: up to `e`, nobody is told anything else because of `b`, and `e` cannot be blocked. So we may use the claim at `E b` for `w` if no first step `q` of `w` sleeps there. Suppose one does. Then `q` does not conflict with `b`, so `q` is not `e`. So `q` lies in `x(b)` and is a first step of `x`. It was asleep at `E`, which the assumption excludes, or done there, and then it would be free. Both are impossible.

*In `b y'`, the steps `b` and `e` are a race as in rule 3.* They conflict. **Here we need that conflicts do not depend on the state.** Every step between them under `→` would lie in `x(b)`, because `w ⊑ y'`, and no step of `x(b)` conflicts with `b`. So there is none.

By rule 3, some first step `r` of `v` is over at `E`, where `v` consists of the steps of `y'` before `e` that do not come after `b`, followed by `e`. There are three possibilities:

- **`r` is `e`.** No step of `x(b)` comes after `b`. So those that come before `e` under `→` are all in `v`. As `e` is a first step of `v`, there are none. So `e` is a first step of `x`.
- **`r` lies in `x(b)`.** In the same way, `r` is a first step of `x(b)` and so of `x`.
- **`r` does not lie in `w`.** All steps that come before `r` under `→` in `b y'` would be in `v`, or `r` would come after `b`. So there are none, and `r` does not conflict with `b`. Nor does `r` conflict with a step of `w`. If it came before that step, `r` would have to lie in `w`, because `w ⊑ y'`. If it came after it, `r` would have a predecessor. Now there are two cases. If `r` is done at `E`, then `x(r)` is longer than `x(b)`, because `r` conflicts with no step of `w`. This contradicts the choice of `b`. If `r` sleeps at `E`, it also sleeps at `E b`, and by rule 2 it goes on sleeping until a step conflicts with it. No step of `y'` before `r` does. So the search could not have run `r`.

In the first two cases, `r` is a first step of `x` and over at `E`. If it sleeps there, this contradicts the assumption on `x`. If it is done, it is free. Both are impossible. ∎

## Theorem 2: the search checks itself

Do the real tools respect `D`? We only know the orders that the search has visited. That is enough.

Call a visited order *clean* if any two of its steps that touch the same record there, at least one of them writing it, are ordered by `→`. So `D` explains everything that happened in this order. The remedy makes every order of the last search clean: such a pair is either already ordered by a chain or put on the list.

**Theorem 2.** *Let a search on the real tools follow the three rules with the list `D`, and let every order that it visited be clean. Then for every complete order `x` it has visited an order `y ~ x`. In `y` every agent is told the same as in `x`, and the records end the same.*

*Proof.* Imagine a second world, the *twin*. It has the same agents and tools, but a step only sees its own past: if `e` reads a record, it gets the value that the last writer among the steps before `e` under `→` has left there, or the value from the start if there is none. If several last writers are not ordered by `→`, the one with the smallest agent number counts.

*(1) The twin respects `D`.* What a step is told and what it writes depends only on the steps before it under `→`. Swapping neighbours that do not conflict keeps `→`.

*(2) In a clean order, the twin and the real tools do the same.* Go through the order step by step. Let them agree up to some step `e`. In both worlds, `e` is the same call. Let its reads have given the same values so far. Then it reads the same record `R` next. The real tools give the value of the last step `c` before `e` that wrote `R`. All steps that wrote `R` before `e` touch the same record as each other and as `e`. As the order is clean, `→` orders all of them, and all come before `e`. So `c` is the last writer in the twin too, and the values agree. So `e` reads, writes and replies the same.

*(3) So the search is also a search on the twin.* It has only seen clean orders. By (1) and Theorem 1, it has visited an order `y ~ x'` for every complete order `x'` of the twin.

*(4) The twin and the real tools do the same in every order.* Suppose not. Take the shortest beginning `u e` of some order in which they differ. They agree on `u`, so the twin can also run `u e`. Let it go on to a complete order `x'`. By (3), the search has visited some `y ~ x'`. In the twin, every step does the same in `y` and in `x'`. As `y` is clean and `→` is the same in both, this holds: *any two steps that touch the same record in the twin's run of `x'`, at least one of them writing it, are ordered by `→`.* Now let `e` run after `u` in both worlds, and let its reads have given the same values so far. Then it reads the same record `R` next. The steps of `u` that wrote `R` are the same in both worlds. By the statement above, `→` orders all of them, and all come before `e`. So both worlds give the value of the same last writer. So `e` does the same in both, against our assumption.

*(5) The end.* By (4), every complete order `x` of the real tools is one of the twin. By (3), the search has visited some `y ~ x`. By (1), the twin tells every agent the same in both, and every step writes the same. By (4), so do the real tools. The steps that write a record are ordered by `→`, so the same one is the last in both orders, and the records end the same. ∎

**In other words:** if the list explains everything that the search has seen, then it explains everything. No separate check of the tools is needed.

**Why pairs and not records.** One could also let every step report all records that it ever touched. The proof would be shorter, but the list would be longer than necessary. If two agents each make a new note, then each note gets number 1 in some orders and number 2 in others. So each agent would seem to touch the other one's note.

## Does our explorer follow the rules?

Four modes of [explorer.py](../src/dpor_explorer/explorer.py) do, for agents that make one call at a time and cannot block each other:

| Rule | Source and persistent sets (`dfs_bt`) | Wakeup sequences, conflicts by record or by table (`dfs_optimal`) |
| --- | --- | --- |
| 1 | Starts with the first step that is not asleep | Follows a planned step. If none is left that can run, it takes the first step that is not asleep |
| 2 | `child_sleep`, from the inherited steps and those already done | The same |
| 3 | `_reverse_bt`: adds a first step of `v`, unless one is wanted, done or asleep | `_wu_insert`: the first element of `v` becomes a branch, unless it is one, is done or sleeps. The rest of `v` is only a hint which step to try next |

- **A wanted step is always run later,** because it was not asleep when it was added and only falls asleep at this node by being done.
- **The hints cannot break rule 1.** If all hinted steps are asleep or impossible, another step is run.
- **All decisions about conflicts go through one function,** `_commutes_at`. It asks the list and adds to it.
- **Everything else in the code** (guards, several open calls, cut-off orders, deferred writes, certificates) does not take part for such agents. [lasting.py](../src/dpor_explorer/lasting.py) raises an error if a workflow needs any of it.

## Tests

[test_dpor_for_tool_calls.py](../tests/test_dpor_for_tool_calls.py):

- **The example.** Textbook Source-DPOR misses the result above in 1 of the 24 ways to number the four agents. With the remedy, no mode misses anything.
- **Random agents.** What an agent calls next depends on all it was told, and what a call touches depends on what it finds. In all four modes, the last search by itself gives the same replies and final records as a search through every order.
- **The rules themselves.** A second search follows only the three rules, and chance decides everything that they leave open. With the remedy it misses nothing. Without it, it misses results in the example.
- **The limits.** Each kind of workflow that the proof does not cover is refused.

## How often it matters

Added on 25 December 2026, and counted again on 1 January 2027 with [more runs of AgentDojo's Workspace](recorded-runs.md#deviations). The [count on recorded runs](recorded-runs.md#4-is-it-enough-to-look-at-two-agents-at-a-time) searched 4,267 groups of three to five recorded agents with the proved search. **In 802 of them it had to start again,** because two calls conflicted only in some orders. So real tools and real agents do have what the example above needs.

Does a textbook search then miss something? [study_plain_dpor.py](../scripts/study_plain_dpor.py) runs one on the same groups. If it never sees a pair of calls both with and without a conflict, it is complete by Theorem 2. Otherwise we compare its ends with those of the proved search. An *end* is the final records together with all that the agents were told. Conflicts are by record and the search uses wakeup sequences, except in the last row. Source: [plain-dpor.json](../runs/recorded-runs/plain-dpor.json).

<!-- table: textbook -->
| Database | Groups | Two calls conflict in some orders only | The textbook search misses an end | Its tool calls | Those of the proved search |
| --- | --- | --- | --- | --- | --- |
| WorkBench | 602 | 49 | 0 | 1,529,239 | 1,571,225 |
| AgentDojo banking | 840 | 33 | 0 | 604,259 | 689,950 |
| AgentDojo Slack | 791 | 158 | 0 | 1,279,748 | 1,733,973 |
| AgentDojo Workspace | 843 | 7 | 0 | 1,395,622 | 1,404,362 |
| τ²-bench retail | 831 | 755 | 0 | 1,228,858 | 4,815,197 |
| τ²-bench airline | 360 | 0 | 0 | 80,654 | 80,654 |
| **All** | 4,267 | 1,002 | 0 | 6,118,380 | 10,295,361 |
| All, with source sets | 4,189 | 922 | 0 | 5,641,605 | 8,864,893 |
<!-- end -->

**It missed nothing in any group.** For 3,265 groups Theorem 2 says so. In the other 1,002 some conflict depends on the order, so a textbook search could have missed an end, but it did not. So for these agents the remedy is a guarantee and not a gain.

**The guarantee has a price.** The proved search makes 68% more tool calls in all, most of them in retail, where it makes four times as many. Elsewhere it makes 12% more. These calls are cheap, because no model is asked.

## What is known and what is new

- **The problem is known.** Katz and Peled ([1992](https://doi.org/10.1016/0304-3975(92)90054-J)) saw that independence which depends on the state needs an extra condition. [Albert and others](https://doi.org/10.1007/978-3-319-96142-2_24) (CAV 2018) say that property 7 then fails.
- **Finer conflicts save work.** Godefroid and Pirottin ([1993](https://doi.org/10.1007/3-540-56922-7_36)) showed this early on, and [Albert and others](https://doi.org/10.1145/3293882.3330565) (ISSTA 2019) let a conflict depend both on the state and on whether anybody looks at the result later.
- **They solve it with the program's code.** Two steps may be swapped if a constraint holds, and it has to go on holding in all later states. A static analysis checks that before the search. They remark that such a condition is easier to check after a search than during it.
- **We have no code to analyse,** only the log of what each call touched. So we do it the other way round: search, remember every conflict, and check at the end. Theorem 2 says that this check is enough. We have not found this rule in the literature, but the search was short, and step 4.20 goes on with it.
- **Transactions.** [Bouajjani, Enea and Román-Calvo](https://doi.org/10.1145/3591243) (PLDI 2023) have a DPOR algorithm for database transactions under weak isolation. There a transaction consists of many steps. In our setting a call runs as a whole. [Gligoric and Majumdar](https://doi.org/10.1007/978-3-642-36742-7_40) (TACAS 2013) search the orders of database applications and ask, as we do, whether two queries conflict by database, table or field.

This is a tool that the study needs, not one of the paper's main results.

## What this does not cover

- **Agents that open several calls at once, and calls that can be blocked,** such as waiting for a lock. Our explorer handles them, and random tests found no miss after the correction of 24 December. There is still no proof.
- **The modes with observers and certificates.** The order study does not use them.
- **Tools that hide what they touch.** If the log leaves out a record, nothing here helps. We test the logs separately (A3 in [order-theory.md](order-theory.md#assumptions)).
