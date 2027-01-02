# Specification for the independent recount of the live trial

For the December trial only. It says how the trial counted, so that you can write a program of your own. It is complete: you need no other page of this project, and none of its code. It holds no result and no hint about one.

**Until you have saved your counts, open nothing else:** no report, no analysis code, no protocol page, no discussion. The [handout](live-trial-recount-handout.md) says what you get, in which order to work, and what to hand in.

*Written on 1 January 2027 by Claude Code from the trial's own program at its commit `d2f5383`. Parts 1 to 4 are the four definitions that were missing. Part 5 was here before. If something is unclear, write down your own reading and go on. Ask nobody who knows the result.*

## 1 When is an outcome wrong, and when is it a silent overlap error?

**Three things to compare.** "Records" are the tables that a run leaves, compared with the start tables: changed cells, deleted records and new records.

| Comparison | What counts | What does not count |
| --- | --- | --- |
| **A. One task alone** | Everything below, and also the wording of new records and the charts. A chart whose file name ends its period on 2023-11-30 is the same as one that ends on 2023-11-29 | The ID of a new record, upper and lower case except in `status`, `list_name` and `board`, the order of the records |
| **B. Two tasks together** | Every changed cell, every deleted record, and all other columns of every new record | The same, and also the columns `event_name`, `task_name`, `subject`, `body` and `notes` **of new records**, and all charts (`plots_data`) |

In a record that was there from the start, the five text columns do count, for example if a task renames a meeting. A cell that ends as it began, apart from upper and lower case where that does not matter, is no change.

**An agent did its task alone** if its run alone leaves the same records as WorkBench's published answer for this task, by comparison A. The published answer is the column `outcome` of the task's row: a list of calls, made in this order on the start tables.

**Two tasks together end right** if the final records are the same, by comparison B, as after WorkBench's answers to both tasks *in one of the two orders*. The answer to the second task is worked out on the tables as the first one has left them:

- WorkBench's published answers name fixed records. So do not simply repeat the second one. Ask what the task's text asks for on the changed tables. WorkBench's own programs in `scripts/data_generation/task_outcome_generation/` do this: each task belongs to a function that looks things up in the tables and lists the calls. The random choices that made the text (names, dates, numbers) stay as the text says them.
- If several records fit, the first one in the table counts. The calendar is sorted by start time for this. Only received e-mails count.
- If nothing fits any more, or a delayed meeting no longer fits into the day, the task asks for no change.
- You may use these programs, or work the answers out by hand from the text and the tables. Say which. **Write down the right final records of every pair, for both orders, before you count anything.**

**A silent overlap error** is a run of two agents at the same time in which all four of these hold:

1. **No news:** neither agent was told anything new (part 2).
2. **Both did their task alone:** make each agent's calls again on start tables that hold only its own changes, with the IDs that its new records get there (part 2). Both leave the right records by comparison A.
3. **The final records are not right,** by comparison B.
4. **No turn explains them.** Let one agent make all its calls, and then the other one, both with the calls of this very run. If the second agent is told nothing new in this turn, compare the final records with those of the run by comparison B. If they are the same, this turn explains the result, and the run is **not** an error, although its records are not right. Try both turns. A turn in which the second agent would be told something new explains nothing, because nobody knows how it would have gone on.

Point 4 matters: the trial counted a silent overlap error, and not every wrong outcome. So count both, and keep them apart.

**A run without news in which an agent did not do its task alone** counts as "no error". It stays in the denominator. So does every run with news.

## 2 Changed identifiers, and what counts as news

**News** is the first reply of a tool that says something else than the same call would have said if the agent had been alone, that is, on tables that hold only its own changes so far. From then on, the run has news, and it stays a run with news whatever happens later.

**The ID of a new record is not news.** WorkBench numbers new records in the order in which they are made. So an agent's new task can get another ID only because the other agent was faster. (If the last record of a table was deleted, the next new one gets its ID again. It still counts as a new record.) The trial treated this as follows:

- **Comparing replies.** For every new record in the tables that the call has opened, as they are after the call, replace its ID in the text of the reply by a label that depends on the record's content only: all its columns without the ID. Then compare the texts letter by letter. If they are the same, the reply is no news. If a new record of the *other* agent shows up in the reply, that is news.
- **Going on with another ID.** Whenever you make an agent's calls again in another order, new records can get other IDs. If a later call of the same agent names such an ID, use the one that the record has in the order that you are following. IDs belong to one of four areas: `event_id` (calendar), `email_id` (e-mail), `task_id` (tasks) and `customer_id` (customers). Two areas can use the same number. The agent goes by the ID that it was told last. Only arguments with these four names are changed. Texts that an agent has written itself stay as they are.

This assumes that an agent does the same with another ID. The trial did not test that.

**What a tool says** is its text. If a tool stops with an exception, the reply is `Error: `, the name of the exception, a colon, a blank and its message, and the agent goes on. A search that finds nothing or a change that is refused is an ordinary reply.

## 3 From runs to the result

**The unit is the pair of tasks.** For each pair:

- **Seen:** the number of silent overlap errors divided by the number of finished runs of the pair.
- **Foretold:** each of the two tasks has five fresh runs alone, numbers 1000 to 1004. That makes 25 combinations. Follow each combination once with the waiting times of every finished run of this pair (part 5). Divide the number of silent overlap errors by 25 times the number of runs. By point 2 above, a combination with an agent that did not do its task alone is no error, but it stays in the denominator.
- **Difference:** seen minus foretold.

**Over all pairs:** the plain average of the differences. Every pair counts the same, whatever its number of runs. The interval is the average ± *t* · *s* / √*n*, where *n* is the number of pairs, *s* the standard deviation of the *n* differences with *n* − 1 in the denominator, and *t* the 97.5% point of the *t* distribution with *n* − 1 degrees of freedom.

**The decision:**

| | Say | If |
| --- | --- | --- |
| First | **Cannot tell** | The average of the foretold shares is below 5%, whatever the difference is |
| Then | **Right** | The whole interval lies strictly between −10 and +10 percentage points |
| | **Wrong** | The average difference is more than 10 points away from 0, and the interval does not contain 0 |
| | **Cannot tell** | Everything else |

Do the same for the share of runs with news. Here success alone does not matter: every combination counts, also if an agent failed. There is no verdict for news.

## 4 Versions and files

| What | Which |
| --- | --- |
| WorkBench | [olly-styles/WorkBench](https://github.com/olly-styles/WorkBench), commit `49c7dfd00c03d384ec59ea57374f50b766aa5613` |
| Fingerprint of its 52 files that matter | `dc98f84cee702cf1071be56da66ec9e06df2ca930c1b57e481bc19a1a7806090` |
| `replies.jsonl` | SHA-256 `b006891e2cd54ca5b6c3b319c4a891144f09878a41023716d34900c313ed292c` |
| `together.jsonl` | SHA-256 `eb7126df76cf44694d6234116cd4ae224341537fabf65b9204264eb51f1282b1` |
| Python and packages | The trial's program was last checked with Python 3.12.13, pandas 3.1.2 and NumPy 2.5.5. Write down yours |

This prints the fingerprint. Run it in the folder of WorkBench:

```bash
{ find src/tools -maxdepth 1 -name '*.py'; ls src/data_generation/data_generation_utils.py src/evals/agent.py src/evals/inference.py scripts/data_generation/sandbox_databases/generate_project_management_data.py scripts/data_generation/seed_data/project_management.json data/raw/email_addresses.csv; find scripts/data_generation/task_outcome_generation -maxdepth 1 -name '*.py'; find data/processed -name '*.csv'; } | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256
```

**A task's name** is its area and its row, counted from 0, in `data/processed/tasks_and_outcomes/<area>_tasks_and_outcomes.csv`. So `calendar-0` is the first row of the calendar file. Do not use the older versions in the folders below it.

**The tools** are in `src/tools/`, and the start tables in `data/processed/`. A search in the calendar gives at most 5 meetings, as in WorkBench. Every argument goes to a tool as text. In the names of the tools, the model writes `_` where WorkBench has a dot.

**`replies.jsonl`** has one reply of the model per line:

- `agent` is the task, `draw` the number of the run, and `position` counts the replies of this agent in this run from 0.
- `message.tool_calls` holds the calls in their order. One reply can hold several. Each has `function.name` and `function.arguments`, which is JSON.
- A call that names no tool, or whose arguments are not valid JSON, never reached a tool. Skip it.
- A reply without a call ends the agent's run.
- The lines with `draw` 0 to 2 were only used to choose the pairs. **Leave them out.** 1000 to 1004 are the fresh runs alone. From 10000 on, both agents worked at the same time.

**`together.jsonl`** has two lines for each run of two agents: one when it began, with nothing but its name, and one when it was finished. Use the finished ones.

- `run` is `workbench/<first task>/<second task>/<number>`.
- `reply_set` is the `draw` of both agents in `replies.jsonl`.
- `acts` lists every call that reached a tool, in the order in which the tools acted: the agent (0 is the first task of the name), the seconds since the start, and whether the call was the first one of a new reply.

**Final records of a run of two agents:** make the calls of both agents on the start tables in the order of `acts`.

## 5 How to reconstruct the waits

1. Use the two task names in logged order. Within each pair sort the completed runs by numeric run index, taken from the final component of `run`. Preserve the original order of `acts` inside each run. The matching draw in the replies file is `reply_set`.
2. Start each agent's previous time at zero for every run. At every action compute current time minus that agent's previous time and update that agent's previous time. For actions flagged as beginning a reply append this delay to a common ordered pool for the pair and to the per-agent reply waits for this run. Separately keep the delay at each within-agent **call** position when the flag is false, and zero there when it is true.
3. For each run and side use a separate Python `random.Random` stream. The trial reported Python 3.12.13. Seed with the literal string formed as `live-trial/{run}/measured/0/{side}/reply` where `{run}` is the full logged run identifier including the database, both task names and run index, and `{side}` is 0 or 1. No braces remain. Use `choice` with replacement over the ordered pool. If the pool is empty, use a single zero.
4. At zero-based reply position n use that agent's measured n-th wait when present, otherwise the n-th choice of this stream, counting from choice zero even for earlier positions that had real waits. Reuse the indexed choice across every solo combination for that run and agent.
5. Each replay starts both agents at zero. Add the relevant reply delay when a new model reply issues calls. Also add the stored within-reply delay by that agent's call position if available, otherwise zero. The two indices advance separately. A batch may contain several calls. Merge the agents' actions chronologically with lower agent index first on a tie, preserving local order.
6. Save the assumptions, program version, per-pair counts, denominators and interval before opening any report. Explain all differences, including any in timing or task interpretation.
