# Technical test: does the study's program work with the real model?

**Written on 2 January 2027, before any request of this test.** Later changes go under "Deviations" with a date and a reason.

The [program of the main study](order-study-program.md) has run on Kaggle only with a stand-in, which answers at once and always does the same. With the real model it has never run. If something breaks there, we want to know it now and not in the middle of 96 GPU hours. This test belongs to step 4.16 of the [checklist](progress-checklist.md).

**It is no part of the main study.** None of its replies counts as a result, and it does not freeze the [draft of the rules](order-study-rules-draft.md).

## What it can spoil, and how we prevent that

- **We must not learn how the main study will end.** So the test only gets the 28 WorkBench tasks of the [live trial](live-trial-protocol.md), where we have already seen what this model does. In the program they are a database of their own, `workbench_seen`. The program refuses to mix it with any other, and for every other database it still wants the frozen rules.
- **The main study needs new replies.** Every request has a random seed. Until today it followed only from the request and the number of its reply set, so the main study would have sent some seeds of our trials once more. Now it also follows from the name of the study, so this test and the main study never share one.
- **No rule may change because of how runs end here.** The result files of the program also say how many runs went wrong. We do not report these numbers and do not use them. They come from a handful of runs and would say little. The [script that judges this test](../scripts/check_technical_test.py) prints none of them.

## Model

Exactly as in the [draft](order-study-rules-draft.md) for the main model: the file `Qwen3.5-35B-A3B-Q4_K_M.gguf`, commit `bc014a1`, SHA-256 `3b46d1066bc91cc2d613e3bc22ce691dd77e6f0d33c9060690d24ce6de494375`, llama.cpp build b13712, on Kaggle's two free T4 GPUs, with four requests at once.

**Model: qwen3.5-35b-a3b-q4-k-m**

**Settings: `{"max_tokens": 16384, "min_p": 0.0, "parallel_tool_calls": true, "temperature": 0.6, "top_k": 20, "top_p": 0.95}`**

## What runs

All ten stages of the main study, in the same order and with the same program, but small: 84 runs alone, four pairs in question L2 with 16 overlapping runs, and 5 or 10 runs for each of the other questions.

**Study: `{"another_number_at_the_end": 5, "another_number_then_calls": 5, "booking_apart": true, "by_group": false, "continued_runs": 200, "continued_runs_with_checks": 10, "control_pairs": 20, "controls": 6, "enough_sets": 2, "errors_checked": 5, "fewest_live_pairs": 2, "fewest_starts": 2, "forecast_timings": 200, "fresh_runs_alone": 32, "fresh_sets": 20, "intervals": "t", "least_forecast": 0.05, "live_pairs": 4, "live_runs": 16, "meets_in": 1, "most_requests": 100, "news_runs_also_in_turn": 5, "pairs_of_each_group": 1, "pairs_per_benchmark": 16, "refused_in_error": 5, "refused_needlessly": 5, "runs_after_a_failure_alone": 5, "runs_again": 4, "runs_beside": 2, "runs_with_news_only_in_a_turn": 5, "same_kind": 2, "seed": "technical-test", "service_minutes": 0, "service_requests": 10, "sessions": 2, "sets": 10, "sets_alone": 3, "timed_runs": 1000, "timed_runs_above_limit": 1000}`**

- **Two sessions on Kaggle.** Question L2 is split into two sessions, and each needs a machine that was started for it. So the second session has to go on from the files of the first one, as in the main study.
- **Size: about 1,100 requests.** A stand-in that repeats public runs of this model needed 1,093. At 2.9 to 4.4 seconds each, as in our two earlier trials, that is 53 to 80 minutes. Loading the model took 8.5 minutes in the live trial, and here it happens twice. So we expect **one and a half to two GPU hours** of the about 30 that are free each week.
- **At most three hours for each session.** Then it stops by itself.

```bash
PYTHONPATH=src .venv/bin/python scripts/send_to_kaggle.py send technical-test --session 1 --stages service alone forecast choose continue excess checks together again answers
PYTHONPATH=src .venv/bin/python scripts/send_to_kaggle.py fetch technical-test --session 1
PYTHONPATH=src .venv/bin/python scripts/send_to_kaggle.py send technical-test --session 2 --stages service alone forecast choose continue excess checks together again answers
PYTHONPATH=src .venv/bin/python scripts/send_to_kaggle.py fetch technical-test --session 2
PYTHONHASHSEED=0 PYTHONPATH=src .venv/bin/python scripts/check_technical_test.py
```

## When the program is ready

All five have to hold:

1. **It reaches the end.** All ten stages are finished after two sessions, without a missing reply.
2. **It goes on where it stopped.** The second session asks nothing that the first one has asked.
3. **Our Mac finds the same numbers.** From the stored replies and times alone, it works out every stage again, and no value differs.
4. **Every reply is a new draw.** No request has a seed that it already had in the Kaggle trial or the live trial. The log now notes the seed of every request.
5. **No overlapping run was cut off,** and every session of question L2 had a machine of its own.

If one of them fails, we repair the program, write down what was wrong, and run the test once more from the start with another seed.

**Also reported, without a verdict:** requests and seconds for each stage, and replies that were too long. If a request takes longer than the 4.4 seconds in our [budget](order-study-rules-draft.md#what-it-costs), the team learns it before the freeze, because then the 96 hours are not enough.

**Expected before the run:** all five hold, and a request takes about 3 seconds.

## What this test cannot show

- **That the main study's results will be right.** It only shows that the program does its work.
- **How the program behaves for eleven hours,** or on the two other benchmarks. Both are new to it in the main study.
- **Anything about the second model,** Nemotron 3.5 Lightning.

## Result

Not run yet.

## Deviations

None so far.
