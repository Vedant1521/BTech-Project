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

## Result

**10 of 20 say yes, which meets the threshold of one half exactly.** One changed judgement would tip it. Read on 24 December 2026; the search returned 61,304 repositories. The number in brackets is the position in the search.

| | Server | Tool | Judged | Fields |
| --- | --- | --- | --- | --- |
| 1 | [n8n-io/n8n](https://github.com/n8n-io/n8n/blob/77c4e637e388a0dbe1324257f0ca1df8412c2c99/packages/cli/src/modules/mcp/tools/search-workflows.tool.ts) (1) | `search_workflows` | Yes | `updatedAt` |
| 2 | [DeusData/codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp/blob/c3e762a8504b65858e26837031cbc564940eaae0/src/mcp/mcp.c) (10) | `list_projects` | No | Name, path, branch |
| 3 | [reactive-resume/reactive-resume](https://github.com/reactive-resume/reactive-resume/blob/e4918189f72fdbfab9b3b4a0f4b17e60f8d2e6eb/packages/api/src/dto/resume.ts) (11) | `list_resumes` | Yes | `updatedAt` |
| 4 | [github/github-mcp-server](https://github.com/github/github-mcp-server/blob/66db608f41cbc014282601e2fbb28179151754d3/pkg/github/minimal_types.go) (15) | `actions_get` | Yes | `updated_at` of a workflow run |
| 5 | [oraios/serena](https://github.com/oraios/serena/blob/4ae5e870e05804d7c05f296f199848061670bbcf/src/serena/tools/file_tools.py) (16) | `read_file` | No | File text only |
| 6 | [yikart/AiToEarn](https://github.com/yikart/AiToEarn/blob/625d43846ee5e1315e1177f166c9084540d075ee/project/aitoearn-backend/apps/aitoearn-server/src/core/content/content.mcp.controller.ts) (18) | `getMediaGroupInfoByName` | Yes | `updatedAt` |
| 7 | [xerj-org/xerj](https://github.com/xerj-org/xerj/blob/4206aa77642eb823dd0dcada40050191ffd403b6/engine/crates/xerj-api/src/memory_api.rs) (19) | `xerj_memory_recall` | No | `recorded_at` only on records with a validity period |
| 8 | [activepieces/activepieces](https://github.com/activepieces/activepieces/blob/80c4ea9af0208be9ddcf7a1ef66f127196130a73/packages/server/api/src/app/mcp/tools/ap-list-flows.ts) (21) | `ap_list_flows` | No | Name, status, trigger |
| 9 | [czlonkowski/n8n-mcp](https://github.com/czlonkowski/n8n-mcp/blob/b633d400451723bcf6a14b2e95122b60fd51c522/src/mcp/handlers-n8n-manager.ts) (25) | `n8n_get_workflow` | Yes | `updatedAt` |
| 10 | [apify/apify-mcp-server](https://github.com/apify/apify-mcp-server/blob/0e8e432674ee17b13c825437c99ad77009513258/src/tools/actors/actor_run_response.ts) (26) | `get-actor-run` | Yes | `finishedAt`, run time |
| 11 | [xpzouying/xiaohongshu-mcp](https://github.com/xpzouying/xiaohongshu-mcp/blob/7f0fe84a319b66d4226d9a71373406b663ffe67c/xiaohongshu/types.go) (34) | `list_feeds` | Unclear | `xsecToken`: the source does not show when it changes |
| 12 | [triggerdotdev/trigger.dev](https://github.com/triggerdotdev/trigger.dev/blob/33ff850594f22d5bb0303c45cc9a5be500c6e039/packages/cli-v3/src/mcp/tools/orgs.ts) (36) | `list_projects` | No | Name, reference, slug |
| 13 | [liketrek/TREK](https://github.com/liketrek/TREK/blob/2dd43678310720997460c618e1d1c0b20167911f/server/src/db/repositories/Trips.repository.ts) (37) | `list_trips` | Yes | `updated_at` |
| 14 | [open-metadata/OpenMetadata](https://github.com/open-metadata/OpenMetadata/blob/85e0177850fa27b0f9c743aa348fc57ee5b0ba5e/openmetadata-mcp/src/main/java/org/openmetadata/mcp/tools/CompanyContextTool.java) (40) | `company_context` | No | None. `get_entity_details` removes `version` and `updatedAt` on purpose |
| 15 | [spree/spree](https://github.com/spree/spree/blob/31135f4c87cb73e334ee5d5d653696d107317a34/spree/core/lib/spree/agent_tools/record_summary.rb) (41) | `search_resources` | No | A summary without times for products and orders. The full record, from `get_resource`, has `updated_at` |
| 16 | [OpenByteInc/QuantDinger](https://github.com/OpenByteInc/QuantDinger/blob/3a8289f64e076f4f89f18f10d6d15a7272447312/backend_api_python/app/routes/agent_v1/strategies.py) (44) | `list_strategies` | Yes | `updated_at` |
| 17 | [ccfos/nightingale](https://github.com/ccfos/nightingale/blob/d62bd97e68eaf0b1d9fcb4a7f6534d6340d79d4c/aiagent/a2a/mcp.go) (48) | `list_alert_rules` | Yes | `update_at` |
| 18 | [0xJacky/nginx-ui](https://github.com/0xJacky/nginx-ui/blob/501eaa9a83e9bfc249bdff041d207a7d7ee5e712/mcp/certificate/view.go) (51) | `certificate_list` | Yes | `last_attempt_at` |
| 19 | [awslabs/mcp](https://github.com/awslabs/mcp/blob/5ec2f2da85e57fd1c1a59f7cdff63028bd965caa/src/ccapi-mcp-server/awslabs/ccapi_mcp_server/server.py) (60) | `get_resource (Cloud Control API)` | Unclear | Depends on the resource type |
| 20 | [openstatusHQ/openstatus](https://github.com/openstatusHQ/openstatus/blob/705729fb6278f25c3e3d457abef384975a259e70/packages/services/src/agent-tools/page.ts) (62) | `list_status_pages` | No | `id`, `title`, `slug` |

**What the table shows**

- **Every yes is of the kind *record*.** In eight servers the field is the time the record was last changed. In Apify and nginx-ui it is the time of a run or a renewal attempt. No reply has a revision of the whole store or an ID that changes on every call. Those two kinds gave the large numbers in iteration 8, so those numbers do not describe these servers.
- **With last-changed times, the scripted workflows need a median of 2.96 requests per decision**, against 1.96 without. That is just under the 3 that K1 asks for. The agents ignore the field by construction. Record: `runs/p1-reply-metadata/records-200s.json`.
- **Some servers already strip these fields by hand.** OpenMetadata removes `version` and `updatedAt`, and Spree's search and openstatus return short summaries. This is the "strip it by hand" objection in practice.
- **Stripping can also be wrong.** reactive-resume tells the agent to pass the `updatedAt` it last read when it edits, and rejects the edit if the record has changed since ([tool description](https://github.com/reactive-resume/reactive-resume/blob/e4918189f72fdbfab9b3b4a0f4b17e60f8d2e6eb/packages/mcp/src/tool-meta.ts)). massCode and Jantt, further down the search, do the same with a revision. An agent there needs the field, so a mask would break it. These are candidates for the counterexamples the paper needs. A [second look](server-checks.md#result) at the 20 servers found such a check in seven of them.

**Passed over** among the first 62, by the main reason:

- **Only reads, or keeps no records that a tool changes:** D4Vinci/Scrapling (2), koala73/worldmonitor (4), mvanhorn/last30days-skill (5), upstash/context7 (7), sansan0/TrendRadar (8), assafelovic/gpt-researcher (17), Evil0ctal/Douyin_TikTok_Download_API (27), modelscope/FunASR (28), yusufkaraaslan/Skill_Seekers (42), tonhowtf/omniget (43), JoeanAmier/XHS-Downloader (47), gary23w/f-ck_data_brokers (55).
- **Client, framework, SDK, agent harness, skill pack or course:** google-gemini/gemini-cli (3), ruvnet/ruflo (6), modelcontextprotocol/python-sdk (22), 1Panel-dev/MaxKB (24), wanshuiyin/Auto-claude-code-research-in-sleep (29), rocketride-org/rocketride-server (30), microsoft/mcp-for-beginners (33), modelcontextprotocol/typescript-sdk (45), Ryze-AI-Adgent/open-seo-mcp-claude-skills (49), tadata-org/fastapi_mcp (50), xinnan-tech/xiaozhi-esp32-server (53), Agents365-ai/drawio-skill (56), mcp-use/mcp-use (57), Ryze-AI-Adgent/marketing-engineering-skills (59).
- **Controls a browser, desktop, device or editor:** ChromeDevTools/chrome-devtools-mcp (9), bytedance/UI-TARS-desktop (13), DayuanJiang/next-ai-draw-io (14), pascalorg/editor (20), nukeop/nuclear (31), budtmo/docker-android (39), mrexodia/ida-pro-mcp (46), mobile-next/mobile-mcp (54).
- **Works on one user's own files, session or local jobs:** mksglu/context-mode (12), zhouxiaoka/autoclip (23), kajisho5/ffmpeg-skill (32), MODSetter/SurfSense (35), 0x4m4/hexstrike-ai (38), trailhq/Trail-Code (52), mutonby/openshorts (58).
- **Source of the tool server is not public:** irinabuht12-oss/google-ads-meta-ads-mcp (61).

Most of these were judged from the README or the description, not from the source.

## Deviations

- **An application that ships its own tool server counts as one**, and so does a repository with several servers. For `awslabs/mcp` the first server in the README that fits was judged. The rule did not say so.
- **An ID or creation time that a record gets when it is created does not count.** The agent needs the ID to name the record. Counting them would turn most of the "no" rows into "yes".
- **Closest calls among those passed over:** ruflo, autoclip, openshorts and nuclear keep some records of their own. autoclip returns file times, so including it would have added a yes.
