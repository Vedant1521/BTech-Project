# Map of the recorded runs

Every number in our documents comes from a file here. A record is never edited afterwards. If something turns out to be wrong, the correction gets its own record. Most files say which version of the code made them (`revision`).

A report that is only worked out, from stored replies or public runs, can be made again by a newer program. Then the log says what changed, and the old report stays in the git history.

**What is not here:** the raw replies of the live models, because the terms of the free NVIDIA service may not allow us to publish them (step 4.11 of the [checklist](../docs/progress-checklist.md)). Each live report holds a hash of its replies, so the owner can show later that they are the same ones. The replies of our own trial on Kaggle are not here either. As far as we can tell we may publish them, but nobody has decided it yet.

`Again` says what you need to repeat a record:

- **Nothing**: only the pinned environment (`uv sync --locked --all-extras`).
- **Benchmarks**: `scripts/get_benchmarks.sh`, about 64 MB.
- **Recorded runs**: also `scripts/get_benchmarks.sh --recorded-runs`, another 195 MB.
- **Replies**: the stored replies, which only exist on the computer that ran the live test.
- **Live**: a key for a model. The replies will be different ones.

Run each script as `PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/<name>.py`. The start of every script says which arguments it takes.

`scripts/repeat_results.py` repeats 27 of these results and compares them with the stored files. With `list` it shows which ones were made by code that has changed since.

## The paper that we are writing

| Folder | What it holds | Made by | Again |
| --- | --- | --- | --- |
| [recorded-runs](recorded-runs) | What agents of about 50 models would have done wrong together ([rules and result](../docs/recorded-runs.md)) | `study_recorded_runs` | Recorded runs |
| `recorded-runs/double-bookings.json` | Which models book two meetings at one time even when they take turns | `study_double_bookings` | Recorded runs |
| `recorded-runs/plain-dpor.json` | Would a textbook DPOR search have missed something in the same groups? ([why it could](../docs/dpor-for-tool-calls.md)) | `study_plain_dpor` | Recorded runs |
| `recorded-runs/later-task.json` | How often the later of two tasks hears something new, to compare with [TMerge](../docs/related-work.md) | `study_later_task` | Recorded runs |
| `recorded-runs/intervals.json` | How often our 95% intervals hold the truth | `check_recorded_intervals` | Recorded runs |
| `recorded-runs/draft-checks.json` | Three checks that the [review of our draft](../paper/reviews/round-1.md) asked for ([answers](../docs/recorded-runs.md#three-more-checks)) | `check_draft_claims` | Recorded runs |
| [after-news-check](after-news-check) | The study's rate (`report.json`) and its intervals (`intervals.json`) on made-up agents whose every step is known, **not a result about real agents** | `check_after_news` | Recorded runs |
| [original-tasks](original-tasks) | In which pairs of benchmark tasks order can matter, with scripted agents | `measure_original_tasks` | Benchmarks |
| [live-pilot](live-pilot) | Two live agents at once on WorkBench, three models ([rules and result](../docs/live-pilot-protocol.md)) | `run_live_pilot` | Live |
| `live-pilot/*/predictions.json` | How much of it the runs alone foretell, and what each testing method costs | `report_predictions` | Replies |
| `live-pilot/*/after-news.json` | Do agents that go on from their runs alone end like agents that are asked from the start? ([why](../docs/order-study-program.md#asking-only-after-the-first-news)) | `report_after_news` | Replies |
| `live-pilot/*/write-checks.json` | Which damage two checks would have stopped ([rules and result](../docs/write-checks.md)) | `report_write_checks` | Replies |
| `live-pilot/*/shown-changes.json` | Had an agent been shown the other one's change? | `report_shown_changes` | Replies |
| [pilot-reading](pilot-reading) | Which 20 cases of the pilots two people judge: the seed and the hashes of the page and of the key, but no label. The page and the key stay on one Mac ([how it works](../docs/order-study-program.md#cases-for-the-two-readers)) | `pilot_cases` | Replies |
| [live-checks](live-checks) | The same agents when the tools can refuse a change ([rules and result](../docs/live-checks-protocol.md)) | `run_live_checks` | Live |
| [kaggle-trial](kaggle-trial) | Two open models that we ran ourselves on Kaggle, on the pilot's tasks. **Not part of the study's data** ([rules and result](../docs/kaggle-trial-protocol.md)) | `run_own_model`, started by `send_to_kaggle` | Live |
| [live-trial](live-trial) | Two agents that really act at the same time, on Kaggle: the report, and the list of pairs that could be taken. **Not part of the study's data** ([rules and result](../docs/live-trial-protocol.md)) | `run_live_trial`, started by `send_to_kaggle` | Live |
| [order-study](order-study) | Tests of the study's program with stand-in models, **not results**, and a check of the intervals | `run_order_study --rehearse`, `check_intervals` | Nothing |
| [order-study-rehearsal](order-study-rehearsal) | The study, stopped by force and going on, next to one without a stop. And the study in parts by several people (`parts.json`), next to one in one piece. `on-kaggle.json` is a study that real Kaggle machines made. Made-up store, **not results** ([stops](../docs/order-study-program.md#on-kaggle-in-sessions), [parts](../docs/order-study-program.md#parts-that-teammates-make), [Kaggle](../docs/order-study-program.md#on-real-kaggle-machines)) | `rehearse_sessions`, `rehearse_parts` | Nothing, but it stops at other moments each time |
| [order-study-sizing](order-study-sizing), [task-overlap](task-overlap) | How large the study has to be, for its first design and for the [draft of new rules](../docs/order-study-rules-draft.md) (`forecast-test.json`, `check-test.json`). `one-guess.json` asks whether a forecast could be told from one guess for all pairs | `size_order_study`, `size_forecast_test`, `size_check_test`, `size_one_guess`, `measure_task_overlap` | Nothing, except the live half |

## The first idea, set aside

| Folder | What it holds | Made by | Again |
| --- | --- | --- | --- |
| [k1-nemotron](k1-nemotron), [k1-rehearsal](k1-rehearsal) | K1 with a live model and with scripted agents ([rules and result](../docs/k1-protocol.md)) | `run_k1` | Live, nothing |
| [k1-qwen](k1-qwen) | Three requests that this model never answered | `run_k1` | – |
| [k2-nemotron](k2-nemotron) | K2 ([rules and result](../docs/k2-protocol.md)) | `run_k2` | Live |
| [p0-search-baseline](p0-search-baseline), [p0-reuse-baseline](p0-reuse-baseline) | DPOR against a search that joins equal states, and RECONTEST | `measure_search_cost`, `measure_reuse_baselines` | Nothing |
| [p1-ported-workflows](p1-ported-workflows), [p1-reply-metadata](p1-reply-metadata) | Size of six larger workflows, and what times in replies do to it | `measure_ported`, `measure_reply_metadata` | Nothing |

## The first version

| Folder | What it holds | Made by | Again |
| --- | --- | --- | --- |
| [confirmatory-v2.1](confirmatory-v2.1) | The frozen December run ([decision](../docs/m19-claim-decision.md)). It verifies at commit `bc47d97` | `run_confirmatory_v2` | Nothing |
| [confirmatory-v2.2](confirmatory-v2.2) | The same run with the repaired explorer, and a comparison with the old one, value by value ([rules and result](../docs/protocol-v2.2.md)) | `run_confirmatory_v2`, `compare_confirmatory` | Nothing, about seven minutes |
| [report-table-check](report-table-check) | Every count in the tables of the BTech report, next to what our code gives at three versions ([result](../docs/btech-report-check.md)) | `check_report_tables`, `check_old_reuse_rows` | Nothing, about three minutes |
| [corrections-2026-12-23](corrections-2026-12-23) | The part of it that a mistake in the U3 test had made wrong | `run_staged_workflow` | Nothing |
| [soundness-2026-12-24](soundness-2026-12-24) | 40,000 random tests of the repaired explorer, and what the one before had missed | `run_soundness_stress` | Nothing |
| [step4-soundness-cbmc-mutants](step4-soundness-cbmc-mutants) | Planted faults, and a comparison with the model checker CBMC | `run_cbmc_differential`, `tests/mutant_harness.py` | CBMC 5.95.1 |
| [witnesses](witnesses) | Orders that break a rule, stored under the hash of their content | `run_confirmatory_v2`, checked by `reproduce_from_manifests` | Nothing |
