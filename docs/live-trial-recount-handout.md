# Handout for the person who recounts the live trial

Thank you for doing this. You check one small experiment of ours with a program of your own. This page and the [specification](live-trial-recount-timing.md) are all you need to read. Neither says what came out.

## What the experiment was

A language model did office tasks with the tools of WorkBench, a public benchmark: a calendar, e-mail, tasks, customers. First each task alone, several times. Then two agents worked on the same records at the same time, each on its own task. The question is how often this ends wrong although neither agent was told anything unusual, and whether the runs alone had foretold it.

You need no model, no key and no graphics card. All replies are stored. An ordinary computer is enough.

## What you get

| | File | From |
| --- | --- | --- |
| 1 | This page | The team |
| 2 | [The specification](live-trial-recount-timing.md) | The team |
| 3 | `replies.jsonl` and `together.jsonl` | The team, sent privately. **Do not pass them on** |
| 4 | WorkBench at the commit named in part 4 of the specification | GitHub |

## What not to open

Our repository is public, and the results are in it. **Until step 5 below is done, please open nothing there:** no report, no code, no protocol, no log, no summary, no chat with us about results. If you have seen a result already, tell us, and somebody else will do the recount.

## What to do

1. Check the three SHA-256 values and the fingerprint in part 4 of the specification. If one differs, stop and tell us.
2. Write your own program, in any language. WorkBench's own tools and answer programs may be used as they are.
3. Write down the right final records of each pair before you count.
4. Run it.
5. **Save the answers below, send them to the team, and keep a copy with its date.** From then on they do not change.
6. Only now open our report. Explain every difference, also the ones that turn out to be your mistake or ours.

If the specification leaves something open, choose a reading, write it down and go on. Please do not ask us what we did, because the answer might tell you the result. If two readings are possible, give the counts for both.

## What to hand in

**For each pair of tasks:**

- Its two tasks
- Finished runs
- Runs with news
- Runs without news in which an agent did not do its task alone
- Runs without news that end wrong although both agents did their task alone, and how many of them a turn explains
- **Silent overlap errors**
- For each task: how many of its five fresh runs alone did the task
- **Foretold share of silent overlap errors,** and foretold share of runs with news

**Over all pairs:**

- Number of pairs
- **Average difference, 95% interval, and what the decision table says**
- The same average and interval for the share of runs with news

**About your work:**

- Your program, with the versions of the language and the packages
- Every reading that you had to choose
- Whether you used WorkBench's answer programs or worked out the right records by hand
- Whether you used an AI tool, and for what. If an AI wrote the program, it must not have seen our repository or our chats either
- Your name or a sign for it, and the date
