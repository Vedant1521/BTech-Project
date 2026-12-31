# Where the numbers of the paper come from

Written by [make_paper.py](../../scripts/make_paper.py). Do not edit. The tables and the figure read the same files.

| Macro | Value | Meaning | File | Where |
| --- | --- | --- | --- | --- |
| `\DraftDate` | 27 December 2026 | day of this draft | [make_paper.py](../../scripts/make_paper.py) | DRAFT |
| `\UsableRuns` | 19,252 | usable recorded runs | [report.json](../../runs/recorded-runs/report.json) | runs, sum of `usable` without those that are left out |
| `\ADModels` | 22 | models in agentdojo | [report.json](../../runs/recorded-runs/report.json) | runs, without those that are left out |
| `\TauModels` | 4 | models in retail | [report.json](../../runs/recorded-runs/report.json) | runs, without those that are left out |
| `\TimedRuns` | 200 | timed runs per pair | [report.json](../../runs/recorded-runs/report.json) | settings/timed_runs |
| `\AllPairs` | 4,696,729 | pairs of tasks, summed over models | [report.json](../../runs/recorded-runs/report.json) | databases/\*/by_model/\*/number_of_pairs |
| `\WBModels` | 24 | models in WorkBench | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/models |
| `\WBMeet` | 1.6% | pairs in which order can matter | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/mean_of_the_models/order_can_matter |
| `\WBNoTurn` | 0.11% | pairs in which no turn explains some order | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/mean_of_the_models/no_turn_explains_it |
| `\WBAtRisk` | 0.03% | pairs at risk | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/mean_of_the_models/at_risk |
| `\WBChance` | 0.01% | runs of two tasks that end in an error | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/mean_of_the_models/chance |
| `\WBNews` | 0.55% | runs with news | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/mean_of_the_models/news |
| `\WBUpper` | 0.56% | runs with an error or news | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/mean_of_the_models/upper_bound |
| `\WBChanceAtRisk` | 29% | runs that end in an error, in pairs at risk | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/mean_of_the_models/chance_at_risk, measured |
| `\WBChanceLowest` | 19% | the same, lowest of the other timings | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/mean_of_the_models/chance_at_risk, \* |
| `\WBChanceHighest` | 52% | the same, highest of the other timings | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/mean_of_the_models/chance_at_risk, \* |
| `\WBAtRiskOfMeeting` | 1.2% | pairs at risk per pair in which order can matter, mean of the models | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/by_model/\*/number_of_pairs_at_risk, order_can_matter |
| `\WBStoppedBoth` | 82% | errors that the two simple checks stop | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/mean_of_the_models/errors_stopped_by_check, both |
| `\WBNeedlessBoth` | 0.22% | runs that they refuse without need | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/mean_of_the_models/needlessly_stopped_by_check, both |
| `\WBNeedlessLooks` | 0.21% | runs that the check of all looks refuses without need | [report.json](../../runs/recorded-runs/report.json) | databases/workbench/mean_of_the_models/needlessly_stopped_by_check, all looks |
| `\WBPairsAtRiskSomeModel` | 258 | pairs of tasks at risk with some model | [pairs-at-risk.json](../../runs/recorded-runs/pairs-at-risk.json) | rows of WorkBench |
| `\WBKindsAtRisk` | 64 | pairs of templates among them | [pairs-at-risk.json](../../runs/recorded-runs/pairs-at-risk.json) | templates |
| `\WBTemplates` | 69 | templates in WorkBench | [intervals.json](../../runs/recorded-runs/intervals.json) | templates |
| `\WBTemplatesAtRisk` | 26 | of them in a pair at risk | [pairs-at-risk.json](../../runs/recorded-runs/pairs-at-risk.json) | templates |
| `\WBCases` | 1,031 | pairs at risk, summed over the models | [pairs-at-risk.json](../../runs/recorded-runs/pairs-at-risk.json) | chance |
| `\WBHarm` | 0.01% | pairs at risk of a double booking or a lost change, mean of the models | [pairs-at-risk.json](../../runs/recorded-runs/pairs-at-risk.json) | what_is_wrong, chance |
| `\WBHarmModels` | 23 | models with such a pair | [pairs-at-risk.json](../../runs/recorded-runs/pairs-at-risk.json) | what_is_wrong, chance |
| `\WBHarmCases` | 32% | their share of all cases | [pairs-at-risk.json](../../runs/recorded-runs/pairs-at-risk.json) | what_is_wrong, chance |
| `\WBMildCases` | 46% | share of the cases in which a booking and a clean-up miss each other | [pairs-at-risk.json](../../runs/recorded-runs/pairs-at-risk.json) | what_is_wrong, templates, chance |
| `\WBPairsEveryModel` | 99 | pairs of tasks at risk with every model that did both right | [pairs-at-risk.json](../../runs/recorded-runs/pairs-at-risk.json) | chance, right_alone |
| `\EveryModelMedian` | 8 | models that did both tasks of such a pair right, median | [draft-checks.json](../../runs/recorded-runs/draft-checks.json) | pairs_in_which_every_model_is_at_risk/median_of_the_models_that_did_both_right |
| `\OthersChanceAll` | 28% | chance of the other models in the same pairs, all | [draft-checks.json](../../runs/recorded-runs/draft-checks.json) | chance_in_a_pair_at_risk/all/chance_of_the_other_models |
| `\OwnChanceTwice` | 20% | chance of the models that picked the pair, double bookings | [draft-checks.json](../../runs/recorded-runs/draft-checks.json) | chance_in_a_pair_at_risk/double bookings/chance |
| `\OthersChanceTwice` | 1.2% | chance of the other models in the same pairs, double bookings | [draft-checks.json](../../runs/recorded-runs/draft-checks.json) | chance_in_a_pair_at_risk/double bookings/chance_of_the_other_models |
| `\ApartPairs` | 22,000 | random pairs of runs that share no written record, followed in every order | [draft-checks.json](../../runs/recorded-runs/draft-checks.json) | pairs_that_share_nothing/\*/pairs |
| `\ApartWB` | 10,000 | of them in WorkBench | [draft-checks.json](../../runs/recorded-runs/draft-checks.json) | pairs_that_share_nothing/workbench/pairs |
| `\ApartShare` | 76% | share of WorkBench's pairs that share no written record | [draft-checks.json](../../runs/recorded-runs/draft-checks.json) | pairs_that_share_nothing/workbench/share_of_random_pairs_that_share_nothing |
| `\ApartMissed` | 0.03% | the largest share of them in which order could matter, with 95% confidence | [draft-checks.json](../../runs/recorded-runs/draft-checks.json) | pairs_that_share_nothing/workbench/at_most_with_95_percent |
| `\SharedAlarms` | 1 | of the pairs that share a record, those in which only this check raises an alarm | [draft-checks.json](../../runs/recorded-runs/draft-checks.json) | pairs_that_share_something/\*/only_this_test_says_so |
| `\SharedPairs` | 2,100 | pairs that share a written record, for the same check | [draft-checks.json](../../runs/recorded-runs/draft-checks.json) | pairs_that_share_something/\*/pairs |
| `\TwicePairs` | 158 | pairs of tasks at risk of a double booking | [double-bookings.json](../../runs/recorded-runs/double-bookings.json) | pairs_of_tasks |
| `\TwiceOnlyOverlap` | 15% | models that book twice in such a pair only when they overlap | [double-bookings.json](../../runs/recorded-runs/double-bookings.json) | all_models |
| `\TwiceTwoModels` | 96% | share of these cases that come from two models | [double-bookings.json](../../runs/recorded-runs/double-bookings.json) | by_model/\*/only_when_they_overlap |
| `\TwiceEvenInTurn` | 85% | models that do so even in turn | [double-bookings.json](../../runs/recorded-runs/double-bookings.json) | all_models |
| `\BankMeet` | 15% | pairs in which order can matter, agentdojo_banking | [report.json](../../runs/recorded-runs/report.json) | databases/agentdojo_banking/mean_of_the_models/order_can_matter |
| `\SlackMeet` | 26% | pairs in which order can matter, agentdojo_slack | [report.json](../../runs/recorded-runs/report.json) | databases/agentdojo_slack/mean_of_the_models/order_can_matter |
| `\RetailMeet` | 1.5% | pairs in which order can matter, retail | [report.json](../../runs/recorded-runs/report.json) | databases/retail/mean_of_the_models/order_can_matter |
| `\AirlineMeet` | 1.4% | pairs in which order can matter, airline | [report.json](../../runs/recorded-runs/report.json) | databases/airline/mean_of_the_models/order_can_matter |
| `\CorAll` | 0.83 | rank correlation of tasks done right alone and pairs at risk, all_pairs | [report.json](../../runs/recorded-runs/report.json) | better_models/all_pairs/at_risk/correlation |
| `\PAll` | <0.001 | its p-value (permutations, two-sided) | [report.json](../../runs/recorded-runs/report.json) | better_models/all_pairs/at_risk/p |
| `\CorCommon` | −0.05 | rank correlation of tasks done right alone and pairs at risk, common_pairs | [report.json](../../runs/recorded-runs/report.json) | better_models/common_pairs/at_risk/correlation |
| `\PCommon` | =0.83 | its p-value (permutations, two-sided) | [report.json](../../runs/recorded-runs/report.json) | better_models/common_pairs/at_risk/p |
| `\CorCommonEnds` | −0.44 to 0.36 | 95% interval of this correlation, common_pairs | [draft-checks.json](../../runs/recorded-runs/draft-checks.json) | rank_correlation/common_pairs/interval_95 |
| `\CommonPairs` | 66,476 | pairs that at least three quarters of the models did right | [report.json](../../runs/recorded-runs/report.json) | better_models/number_of_common_pairs |
| `\GroupsPerSize` | 300 | groups drawn per size and database | [report.json](../../runs/recorded-runs/report.json) | settings/groups_per_size |
| `\GroupsAll` | 4,813 | groups drawn | [report.json](../../runs/recorded-runs/report.json) | groups/\*/groups |
| `\GroupsSearched` | 4,495 | groups searched completely | [report.json](../../runs/recorded-runs/report.json) | groups/\*/searched_in_neither_way |
| `\GroupsNotSearched` | 318 | groups that were too large | [report.json](../../runs/recorded-runs/report.json) | groups/\*/searched_in_neither_way |
| `\GroupsWithDpor` | 4,267 | groups searched with DPOR | [report.json](../../runs/recorded-runs/report.json) | groups/\*/searched_with_dpor |
| `\GroupsSearchedAgain` | 802 | groups in which DPOR had to start again | [report.json](../../runs/recorded-runs/report.json) | groups/\*/searched_again_for_a_late_conflict |
| `\GroupsUnexplained` | 1,162 | groups in which no turn explains some order | [report.json](../../runs/recorded-runs/report.json) | groups/\*/no_turn_explains_some_order |
| `\GroupsNew` | 2 | of these, groups in which no two agents alone show it | [report.json](../../runs/recorded-runs/report.json) | groups/\*/smallest_part_with_such_an_order |
| `\TextbookDepends` | 1,002 | groups in which two calls conflict only in some orders | [plain-dpor.json](../../runs/recorded-runs/plain-dpor.json) | textbook/by record/all/a_conflict_depends_on_the_order |
| `\TextbookMisses` | 0 | groups in which it misses an end | [plain-dpor.json](../../runs/recorded-runs/plain-dpor.json) | textbook/by record/all/misses_an_end |
| `\TextbookMissesSets` | 0 | the same with source sets | [plain-dpor.json](../../runs/recorded-runs/plain-dpor.json) | textbook/source sets/all/misses_an_end |
| `\ProvedCosts` | 68% | more tool calls with the proved search | [plain-dpor.json](../../runs/recorded-runs/plain-dpor.json) | textbook/by record/all/calls_of_the_proved_search, calls |
| `\LaterLetter` | 11% | later tasks that hear something that differs by at least a letter, GPT-5.4 | [later-task.json](../../runs/recorded-runs/later-task.json) | by_application/all/share_with_another_letter |
| `\LaterNews` | 2.3% | later tasks that hear real news, GPT-5.4 | [later-task.json](../../runs/recorded-runs/later-task.json) | by_application/all/share_with_news |
| `\LiveForetoldInkling` | 89% | damaged runs in the risky pairs that runs alone foretell, Inkling | [predictions.json](../../runs/live-pilot/inkling/predictions.json) | by_group/risky/of_the_runs_never_in_turn_foretold |
| `\NotForetoldInkling` | 11% | the rest of them, Inkling | [predictions.json](../../runs/live-pilot/inkling/predictions.json) | by_group/risky/of_the_runs_never_in_turn_foretold |
| `\ForetellInkling` | 10 | requests from nothing until the first error, median, predicted from the runs alone, Inkling | [predictions.json](../../runs/live-pilot/inkling/predictions.json) | requests_until_the_first_error/predicted from the runs alone/requests/median |
| `\EveryOrderInkling` | 13 | requests from nothing until the first error, median, every order with DPOR, Inkling | [predictions.json](../../runs/live-pilot/inkling/predictions.json) | requests_until_the_first_error/every order with DPOR/requests/median |
| `\NaturalInkling` | 33 | requests from nothing until the first error, median, natural runs, Inkling | [predictions.json](../../runs/live-pilot/inkling/predictions.json) | requests_until_the_first_error/natural runs/requests/median |
| `\LiveForetoldLightning` | 88% | damaged runs in the risky pairs that runs alone foretell, Lightning | [predictions.json](../../runs/live-pilot/lightning/predictions.json) | by_group/risky/of_the_runs_never_in_turn_foretold |
| `\NotForetoldLightning` | 12% | the rest of them, Lightning | [predictions.json](../../runs/live-pilot/lightning/predictions.json) | by_group/risky/of_the_runs_never_in_turn_foretold |
| `\ForetellLightning` | 11 | requests from nothing until the first error, median, predicted from the runs alone, Lightning | [predictions.json](../../runs/live-pilot/lightning/predictions.json) | requests_until_the_first_error/predicted from the runs alone/requests/median |
| `\EveryOrderLightning` | 12 | requests from nothing until the first error, median, every order with DPOR, Lightning | [predictions.json](../../runs/live-pilot/lightning/predictions.json) | requests_until_the_first_error/every order with DPOR/requests/median |
| `\NaturalLightning` | 20 | requests from nothing until the first error, median, natural runs, Lightning | [predictions.json](../../runs/live-pilot/lightning/predictions.json) | requests_until_the_first_error/natural runs/requests/median |
| `\TrialPairsForecast` | 16 | pairs of the live trial with a forecast | [report.json](../../runs/live-trial/live/report.json) | pairs_with_a_forecast |
| `\TrialPairs` | 10 | pairs of the live trial | [report.json](../../runs/live-trial/live/report.json) | pairs_chosen |
| `\TrialRuns` | 240 | runs of two agents that really act at the same time | [report.json](../../runs/live-trial/live/report.json) | summary/runs |
| `\TrialErrors` | 43% | of these runs, silent errors | [report.json](../../runs/live-trial/live/report.json) | summary/errors/in_overlapping_runs |
| `\TrialForetold` | 37% | the forecast for them | [report.json](../../runs/live-trial/live/report.json) | summary/errors/foretold |
| `\TrialDifference` | 6.0 | the difference in points | [report.json](../../runs/live-trial/live/report.json) | summary/errors/difference |
| `\TrialLowest` | −2.6 | its 95% interval, lower end | [report.json](../../runs/live-trial/live/report.json) | summary/errors/interval_95 |
| `\TrialHighest` | 14.7 | its 95% interval, upper end | [report.json](../../runs/live-trial/live/report.json) | summary/errors/interval_95 |
| `\TrialLuck` | 14% | trials with such a gap or a larger one if the forecast is exactly right | [forecast-again.json](../../runs/order-study-sizing/forecast-again.json) | the_trial/chance_of_such_a_gap_if_the_forecast_is_right |
| `\TrialForetoldGeneral` | 23% | the forecast with general reply times | [report.json](../../runs/live-trial/live/report.json) | forecast_without_their_times |
| `\TrialRight` | 44% | of these runs, right at the end | [report.json](../../runs/live-trial/live/report.json) | right_ends |
| `\TrialRightApart` | 86% | the same if nobody had overlapped | [report.json](../../runs/live-trial/live/report.json) | right_ends_if_nobody_overlapped |
| `\ErrorPairs` | 16 | pairs of both pilots with an error | [predictions.json](../../runs/live-pilot/inkling/predictions.json) and [predictions.json](../../runs/live-pilot/lightning/predictions.json) | requests_until_the_first_error/\*/pairs |
| `\ErrorPairsForetold` | 14 | of them, pairs in which the forecast finds one | [predictions.json](../../runs/live-pilot/inkling/predictions.json) and [predictions.json](../../runs/live-pilot/lightning/predictions.json) | requests_until_the_first_error/predicted from the runs alone/pairs_where_it_finds_the_error |
| `\TurnLeavesInkling` | 425 | errors without news in the risky pairs whose records a turn leaves too, Inkling | [after-news.json](../../runs/live-pilot/inkling/after-news.json) | by_group/risky/errors_that_a_turn_leaves_too/errors_without_news |
| `\UnseenErrorsInkling` | 1,130 | all errors without news in the risky pairs, Inkling | [after-news.json](../../runs/live-pilot/inkling/after-news.json) | by_group/risky/errors_that_a_turn_leaves_too/errors_without_news |
| `\TurnLeavesLightning` | 0 | errors without news in the risky pairs whose records a turn leaves too, Lightning | [after-news.json](../../runs/live-pilot/lightning/after-news.json) | by_group/risky/errors_that_a_turn_leaves_too/errors_without_news |
| `\UnseenErrorsLightning` | 430 | all errors without news in the risky pairs, Lightning | [after-news.json](../../runs/live-pilot/lightning/after-news.json) | by_group/risky/errors_that_a_turn_leaves_too/errors_without_news |
| `\GoOnSets` | 108 | reply sets of both pilots on which agents that go on were compared | [after-news.json](../../runs/live-pilot/inkling/after-news.json) and [after-news.json](../../runs/live-pilot/lightning/after-news.json) | all/reply_sets |
| `\IntervalSamples` | 2,000 | samples of templates in the test of the intervals | [intervals.json](../../runs/recorded-runs/intervals.json) | samples |
| `\HoldsAtRisk` | 88% | of our 95% intervals for this average hold the truth: at_risk | [intervals.json](../../runs/recorded-runs/intervals.json) | share_of_intervals_that_hold_the_truth/average/at_risk/usual |
| `\HoldsLogAtRisk` | 95% | the same with intervals on a logarithmic scale: at_risk | [intervals.json](../../runs/recorded-runs/intervals.json) | share_of_intervals_that_hold_the_truth/average/at_risk/log |
| `\HoldsChance` | 84% | of our 95% intervals for this average hold the truth: chance | [intervals.json](../../runs/recorded-runs/intervals.json) | share_of_intervals_that_hold_the_truth/average/chance/usual |
| `\HoldsLogChance` | 93% | the same with intervals on a logarithmic scale: chance | [intervals.json](../../runs/recorded-runs/intervals.json) | share_of_intervals_that_hold_the_truth/average/chance/log |
| `\HoldsNews` | 91% | of our 95% intervals for this average hold the truth: news | [intervals.json](../../runs/recorded-runs/intervals.json) | share_of_intervals_that_hold_the_truth/average/news/usual |
| `\HoldsLogNews` | 93% | the same with intervals on a logarithmic scale: news | [intervals.json](../../runs/recorded-runs/intervals.json) | share_of_intervals_that_hold_the_truth/average/news/log |
| `\LogIntervalChance` | [0.0026, 0.029] | 95% interval on a logarithmic scale, in percent: chance | [intervals.json](../../runs/recorded-runs/intervals.json) | mean_of_the_models/chance/interval_95_on_a_log_scale |
| `\LiveRemoved` | 76% | damage in the risky pairs that is gone with two checks | [report.json](../../runs/live-checks/inkling/report.json) | pairs/\*/together/two checks/percent_of_the_damage_removed |
| `\LiveRefusedRight` | 74% | refused runs in the risky pairs that are right by the benchmark | [report.json](../../runs/live-checks/inkling/report.json) | summary/two checks/risky/percent_of_refused_runs_right |
| `\LiveMoreRepliesLowest` | 1.3 | more replies per refused run, lowest pair | [report.json](../../runs/live-checks/inkling/report.json) | pairs/\*/together/two checks/more_replies_per_refused_run |
| `\LiveMoreRepliesHighest` | 4 | the same, highest pair | [report.json](../../runs/live-checks/inkling/report.json) | pairs/\*/together/two checks/more_replies_per_refused_run |
| `\ServersWithCheck` | 7 | servers with a tool that can refuse an outdated change | [server-checks.md](../../docs/server-checks.md) | Result |
| `\Servers` | 20 | servers read | [server-checks.md](../../docs/server-checks.md) | Result |
| `\ToolsWithCheck` | 38 | writing tools with such a check | [server-checks.md](../../docs/server-checks.md) | Result |
| `\ToolsWriting` | 571 | writing tools of these servers | [server-checks.md](../../docs/server-checks.md) | Result |
