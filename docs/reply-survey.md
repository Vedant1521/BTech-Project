# Survey: do real tool servers return fields that differ between schedules?

**Rule fixed on 24 December 2026, before any server was looked at.** What we already knew: some APIs, such as Kubernetes and GitHub, return versions or times. How common this is in tool servers for agents was not known. Changes go under "Deviations".

## Question

In how many of 20 real tool servers does a reply contain a time, an ID or a counter that can differ between two schedules even when every other field in the reply is equal?

Examples: the time or ID of the request, a revision of the whole store, or the time a record was last changed. The last one counts because two schedules that write the same values at different moments return different times.

## Which servers

1. Search GitHub for `topic:mcp-server`, sorted by stars, on 24 December 2026.
2. Go down the list and keep a repository if all of these hold:
   - It is a tool server itself. Lists, frameworks, clients, gateways and tutorials are out.
   - It keeps, or gives access to, records that several agents or users can change: tickets, files, rows, documents, messages, repositories, cluster objects, notes.
   - It has at least one tool that reads such a record and one that changes it.
   - Its source is public.
3. Stop at 20. Servers that control a browser, a desktop or an editor are out, because their state belongs to one session.

Every repository passed over is listed with the reason.

## Which reply

The first tool in the README's order, or in the source if the README lists none, that returns a stored record or a list of them which another tool of the same server can change.

## How it is judged

- Look at what the model receives, in the source at a fixed commit. If the server passes on another API's answer unchanged, use that API's documentation.
- **Yes:** at least one such field. Note its name and its kind: *call* (changes on every call), *store* (changes when anything is written) or *record* (changes when this record is written).
- **No:** none, or the server removes them.
- **Unclear** counts as no.
- The share of yes is compared with one half, as agreed in [updated_plan.md](updated_plan.md#how-k1-and-k2-decide-together).

## Limits

Stars measure attention, not use. One tool per server is judged, by one reader. A second person should check the table before it is cited.

## Deviations

None.
