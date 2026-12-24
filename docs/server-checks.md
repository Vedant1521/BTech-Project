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

- **Counting tools.** The shares below are of all tools that a server does not mark as read-only. That includes tools that only create records, so the shares are a little too low.
- **Patches.** OpenMetadata and awslabs pass on a standard JSON Patch. Such a patch may hold a `test` step, which refuses the change if the old value is gone. We count this as a check by content, although neither tool's description mentions it.
- **nightingale** imports its tools from another repository. We read them there, at the version it imports.

## Result

**Read on 25 December 2026. In 7 of the 20 servers, a tool can refuse an outdated change by version. In 2 more it can only compare the old content. In 11, the last one to write wins.** So by the rule above, such checks exist but are not usual.

They are rare inside the seven servers, too. Only 38 of their 571 writing tools have one, about 7%.

### The seven servers with a check by version

| Server | Tools with the check | Can the agent leave it out? | Where to look |
| --- | --- | --- | --- |
| n8n | 2 of 47: `mutate_agent`, `update_skill` | No | [Agent](https://github.com/n8n-io/n8n/blob/77c4e637e388a0dbe1324257f0ca1df8412c2c99/packages/cli/src/modules/mcp/tools/agents/agent-tools.service.ts#L401), [comparison](https://github.com/n8n-io/n8n/blob/77c4e637e388a0dbe1324257f0ca1df8412c2c99/packages/cli/src/modules/mcp/tools/agents/agent-tools.service.ts#L843), [skill](https://github.com/n8n-io/n8n/blob/77c4e637e388a0dbe1324257f0ca1df8412c2c99/packages/cli/src/modules/mcp/tools/skills/skill-tools.service.ts#L76), [comparison](https://github.com/n8n-io/n8n/blob/77c4e637e388a0dbe1324257f0ca1df8412c2c99/packages/cli/src/modules/skills/services/skill.service.ts#L1233) |
| reactive-resume | 12 of 108: 4 for résumés, 3 for cover letters, 4 for the stages of a job search, 1 for changes suggested by an employer's message | Only in the 4 for résumés | [Résumé](https://github.com/reactive-resume/reactive-resume/blob/e4918189f72fdbfab9b3b4a0f4b17e60f8d2e6eb/packages/mcp/src/tool-meta.ts#L341), [comparison](https://github.com/reactive-resume/reactive-resume/blob/e4918189f72fdbfab9b3b4a0f4b17e60f8d2e6eb/packages/api/src/features/resume/service.ts#L106), [letters](https://github.com/reactive-resume/reactive-resume/blob/e4918189f72fdbfab9b3b4a0f4b17e60f8d2e6eb/packages/api/src/dto/cover-letter.ts#L16), [stages](https://github.com/reactive-resume/reactive-resume/blob/e4918189f72fdbfab9b3b4a0f4b17e60f8d2e6eb/packages/api/src/features/applications/lane-router.ts#L12), [message](https://github.com/reactive-resume/reactive-resume/blob/e4918189f72fdbfab9b3b4a0f4b17e60f8d2e6eb/packages/api/src/features/career/service.ts#L1938) |
| github-mcp-server | 4 of 63: `create_or_update_file`, `merge_pull_request`, `update_pull_request_branch`, `enable_pull_request_auto_merge` | Yes, except when it changes a file | [File](https://github.com/github/github-mcp-server/blob/66db608f41cbc014282601e2fbb28179151754d3/pkg/github/repositories.go#L495), [refusal](https://github.com/github/github-mcp-server/blob/66db608f41cbc014282601e2fbb28179151754d3/pkg/github/repositories.go#L591), [merge](https://github.com/github/github-mcp-server/blob/66db608f41cbc014282601e2fbb28179151754d3/pkg/github/pullrequests.go#L1735), [branch](https://github.com/github/github-mcp-server/blob/66db608f41cbc014282601e2fbb28179151754d3/pkg/github/pullrequests.go#L1919), [auto-merge](https://github.com/github/github-mcp-server/blob/66db608f41cbc014282601e2fbb28179151754d3/pkg/github/pull_request_auto_merge.go#L68) |
| serena | 1 of 22: `replace_in_files` | Yes | [Description](https://github.com/oraios/serena/blob/4ae5e870e05804d7c05f296f199848061670bbcf/src/serena/tools/file_tools.py#L210), [refusal](https://github.com/oraios/serena/blob/4ae5e870e05804d7c05f296f199848061670bbcf/src/serena/util/text_utils.py#L833) |
| n8n-mcp | 1 of 15: `n8n_manage_agents`. It passes the change on to n8n, whose check does the work | No | [Call](https://github.com/czlonkowski/n8n-mcp/blob/b633d400451723bcf6a14b2e95122b60fd51c522/src/mcp/agents-action-map.ts#L76), [refusal](https://github.com/czlonkowski/n8n-mcp/blob/b633d400451723bcf6a14b2e95122b60fd51c522/src/mcp/handlers-agents.ts#L48) |
| Apify | 2 of 22: `update-actor-version`, `delete-actor-version` | Yes, except when it replaces or deletes a file | [Update](https://github.com/apify/apify-mcp-server/blob/0e8e432674ee17b13c825437c99ad77009513258/src/tools/versions/update_actor_version.ts#L119), [file](https://github.com/apify/apify-mcp-server/blob/0e8e432674ee17b13c825437c99ad77009513258/src/tools/versions/update_actor_version.ts#L267), [delete](https://github.com/apify/apify-mcp-server/blob/0e8e432674ee17b13c825437c99ad77009513258/src/tools/versions/delete_actor_version.ts#L57) |
| TREK | 16 of 294: 8 for tours, 8 for photo books | In 7 of the 16 | [Tour](https://github.com/liketrek/TREK/blob/2dd43678310720997460c618e1d1c0b20167911f/server/src/nest/tours/hike-plan.mcp.ts#L91), [comparison](https://github.com/liketrek/TREK/blob/2dd43678310720997460c618e1d1c0b20167911f/server/src/nest/tours/hike-plan.service.ts#L408), [optional for books](https://github.com/liketrek/TREK/blob/2dd43678310720997460c618e1d1c0b20167911f/shared/src/book/book-ops.schema.ts#L262), [comparison](https://github.com/liketrek/TREK/blob/2dd43678310720997460c618e1d1c0b20167911f/server/src/nest/journey/journey-book.service.ts#L270) |

- **What the agent passes** is a revision number, a hash, the ID of a commit or the time of the last change. In one tool of reactive-resume, the server itself remembers the version.
- **Does the agent know?** In all seven servers, the text of a tool names the value to pass. But six tools of TREK take a version that no text explains, and reactive-resume does not mention the one it remembers itself.
- **What a refused agent is told.** Six of the seven say that the record has changed and tell the agent to read it again. Apify names the check that failed and the current revision. Our live test uses [the same kind of message](live-checks-protocol.md).
- **Some of these checks have a gap of their own.** Apify's tool compares and saves in two steps, and says itself that a save in between goes [unnoticed](https://github.com/apify/apify-mcp-server/blob/0e8e432674ee17b13c825437c99ad77009513258/src/tools/versions/update_actor_version.ts#L407).

### The two servers with a check by content only

- **OpenMetadata:** `patch_entity`, 1 of 5 writing tools. The patch may hold a [`test` step](https://github.com/open-metadata/OpenMetadata/blob/85e0177850fa27b0f9c743aa348fc57ee5b0ba5e/openmetadata-mcp/src/main/java/org/openmetadata/mcp/tools/PatchEntityTool.java#L103).
- **awslabs/mcp:** `update_resource`, 1 of 3. It also [allows `test`](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/ccapi-mcp-server/awslabs/ccapi_mcp_server/cloud_control_utils.py#L92). AWS then [refuses the whole change](https://docs.aws.amazon.com/cloudcontrolapi/latest/userguide/resource-operations-update.html).

Five of the seven servers above also have tools that compare the old content: n8n, reactive-resume, serena, n8n-mcp and Apify.

### The eleven servers without a check

One example for each. None of them asks for a version or for the old content.

| Server | For example |
| --- | --- |
| nginx-ui | [`nginx_config_modify`](https://github.com/0xJacky/nginx-ui/blob/501eaa9a83e9bfc249bdff041d207a7d7ee5e712/mcp/config/config_modify.go#L29) replaces a whole file |
| QuantDinger | [`update_strategy`](https://github.com/OpenByteInc/QuantDinger/blob/3a8289f64e076f4f89f18f10d6d15a7272447312/mcp_server/src/quantdinger_mcp/server.py#L734) |
| openstatus | [`update_monitor`](https://github.com/openstatusHQ/openstatus/blob/705729fb6278f25c3e3d457abef384975a259e70/packages/services/src/agent-tools/monitor.ts#L852) |
| spree | [`update_resource`](https://github.com/spree/spree/blob/31135f4c87cb73e334ee5d5d653696d107317a34/spree/core/app/tools/spree/agent_tools/update_resource.rb#L7) |
| codebase-memory-mcp | [`manage_adr`](https://github.com/DeusData/codebase-memory-mcp/blob/c3e762a8504b65858e26837031cbc564940eaae0/src/mcp/mcp.c#L868) replaces a whole document |
| AiToEarn | [`updateChannelPublishAt`](https://github.com/yikart/AiToEarn/blob/625d43846ee5e1315e1177f166c9084540d075ee/project/aitoearn-backend/apps/aitoearn-server/src/core/channels/mcp/channels.mcp.controller.ts#L115) |
| xerj | [`xerj_memory_store`](https://github.com/xerj-org/xerj/blob/4206aa77642eb823dd0dcada40050191ffd403b6/engine/crates/xerj-mcp/src/lib.rs#L1788) replaces a memory with the same ID |
| activepieces | [`ap_update_record`](https://github.com/activepieces/activepieces/blob/80c4ea9af0208be9ddcf7a1ef66f127196130a73/packages/server/api/src/app/mcp/tools/ap-update-record.ts#L17) |
| xiaohongshu-mcp | [`favorite_feed`](https://github.com/xpzouying/xiaohongshu-mcp/blob/7f0fe84a319b66d4226d9a71373406b663ffe67c/mcp_server.go#L481) |
| trigger.dev | [`set_dashboard_widgets`](https://github.com/triggerdotdev/trigger.dev/blob/33ff850594f22d5bb0303c45cc9a5be500c6e039/packages/cli-v3/src/mcp/config.ts#L209) replaces every widget |
| nightingale | [`update_dashboard_panels`](https://github.com/n9e/n9e-mcp-server/blob/v0.2.0/pkg/api/dashboards.go#L264) replaces the whole configuration. It asks the agent to read it first, but does not check |

### Checks that agents cannot use

- **OpenMetadata** can refuse an outdated change by version [in its API](https://github.com/open-metadata/OpenMetadata/blob/85e0177850fa27b0f9c743aa348fc57ee5b0ba5e/openmetadata-service/src/main/java/org/openmetadata/service/jdbi3/EntityRepository.java#L5873). The tool does not use this, and it [removes the version](https://github.com/open-metadata/OpenMetadata/blob/85e0177850fa27b0f9c743aa348fc57ee5b0ba5e/openmetadata-mcp/src/main/java/org/openmetadata/mcp/tools/GetEntityTool.java#L60) from what the agent reads.
- **spree** checks a version when someone [edits an e-mail template](https://github.com/spree/spree/blob/31135f4c87cb73e334ee5d5d653696d107317a34/spree/api/app/controllers/spree/api/v3/admin/email_templates_controller.rb#L38). The agent's tools do not reach that part.
- **TREK** has a check for places, but `update_place` [sends no version](https://github.com/liketrek/TREK/blob/2dd43678310720997460c618e1d1c0b20167911f/server/src/nest/places/places.mcp.ts#L250).

### New records

Three servers can refuse a new record because the list has changed. That is the idea of our [check against double bookings](write-checks.md).

- **reactive-resume:** a new stage of a job search needs the [revision of the list of stages](https://github.com/reactive-resume/reactive-resume/blob/e4918189f72fdbfab9b3b4a0f4b17e60f8d2e6eb/packages/api/src/features/applications/lanes.ts#L172).
- **TREK:** a new stop needs the [revision of the tour](https://github.com/liketrek/TREK/blob/2dd43678310720997460c618e1d1c0b20167911f/server/src/nest/tours/tour-stops.mcp.ts#L44).
- **Apify:** a new file is refused if any other file has changed, but only if the agent passes the revision.

In all three, the list belongs to one record that has a revision of its own. TREK is the only one of the 20 with bookings, and there the check is missing: [`create_reservation`](https://github.com/liketrek/TREK/blob/2dd43678310720997460c618e1d1c0b20167911f/server/src/nest/reservations/reservations.mcp.ts#L363) takes no version.

### Against what I expected

- **By version:** seven servers, not three to five.
- **By content only:** two, as expected. But serena is not one of them, because it can also compare a version.
- **New records:** I expected none. That was wrong.

### What it means for the paper

- **The check itself is not our idea.** Real servers have it. What we add is how much damage it prevents, what it costs, and what agents do after a refusal.
- **Agents can use such a check.** In our [live test](live-checks-protocol.md#result), every refused agent looked again and ended as if the agents had taken turns. That was one good model.
- **There is something to recommend.** 11 of 20 servers have no such check, and in the others most tools lack it. OpenMetadata shows how it gets lost: the tool leaves out a check that its API has.
- **Our live test is kinder than most real tools.** In [step 4.9](live-checks-protocol.md), the tools remember what each agent has seen. In 37 of the 38 real tools the agent has to pass the version itself, and in 16 it can leave it out. Whether agents do this reliably is not tested.
