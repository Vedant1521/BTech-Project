# Survey: can real tool servers refuse an outdated change?

**Step 4.10 of the [checklist](progress-checklist.md). Rules fixed on 25 December 2026, before any tool was looked at for this question.** Changes go under "Deviations".

On WorkBench, a check in the tools prevents most of the damage that two agents do to each other ([step 4.8](write-checks.md#result)). WorkBench is a benchmark. Can real tool servers do the same?

## What we knew before

- reactive-resume can. It asks the agent for the `updatedAt` that it last read, and refuses the edit if the record has changed since. We found this in the [first survey](reply-survey.md#result).
- GitHub's public API needs the current `sha` of a file to change it. Whether its tool server passes this on was not checked.
- massCode and Jantt can, too. They are not among the 20.

## Question

In how many of the 20 servers of the [first survey](reply-survey.md#which-servers) can a tool refuse to change a record because the record is no longer as the agent saw it?

## How it is judged

- **The same 20 servers at the same commits.** For `awslabs/mcp`, only the server that was judged there.
- **Which tools:** all tools of the server that change or delete an existing record.
- **Yes:** at least one of these tools compares the record with something that the agent read before, and refuses the change if it no longer fits. There are two kinds:
  - **By version:** the agent passes a version number, a last-changed time or a hash. Or the server itself remembers what it has shown to this agent.
  - **By content:** the agent passes the old text or value, and it must still be there. This protects only the part that is replaced.
- **No:** the last one to write wins. Unclear counts as no.
- **Only what the agent can use counts.** If the API behind the tool has such a check but the tool does not pass it on, the answer is no. We note it.
- **Other refusals do not count,** such as "this order is already paid" or "this name is taken". They look at the record, but not at what the agent knew.

For every yes we also note:

- how many of the server's tools that change a record have the check
- whether the agent can leave it out
- whether the tool's description tells the agent about it
- what a refused agent is told

**New records.** Double bookings need another check: refuse a new record if the list has changed since the agent looked. We note every tool that can do this.

## What we will say

- **10 or more of 20:** such checks are common, and a tool without one is behind.
- **1 to 9:** they exist but are not usual. The paper can recommend them and name examples.
- **None:** cannot happen, because reactive-resume has one.

Checks by version and by content are counted separately. The headline number is the one by version, because only this kind protects the whole record.

## How it is done

1. List the server's tools from its source at the pinned commit, and read the inputs and the code of those that change a record.
2. Search the tool code for words such as `version`, `revision`, `etag`, `if-match`, `expected`, `sha`, `hash`, `updatedAt`, `conflict`, `stale`, `409` and `412`, and explain every hit that looks like a check.
3. If the tool passes the change on to another API, look at what it sends.

## Expected before looking

Three to five of 20 by version, and one or two more by content, above all serena, which edits files. No server can refuse a new record because a list has changed.

## Limits

One reader. A second person has to check the table before it is cited. The servers were picked by stars, which measure attention, not use.

## Deviations

None so far.

## Result

Not done yet.
