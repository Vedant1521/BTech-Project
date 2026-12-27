# Can solo runs predict concurrent agent failures?

**Second opinion for the team and supervisor · 27 December 2026 · Step 4.11**

Codex prepared this review from repository revision `e6f6795`, the saved Qwen trial and the sources linked below. It is an AI review, with an exploratory reanalysis of existing data. The team owns the decisions. The [checklist](progress-checklist.md) and [draft protocol](order-study-rules-draft.md) remain unchanged. The analysis used stored traces without new experimental model requests.

## 1. Verdict

ICSE 2028 is worth targeting, but I would recommend rejection of the current draft. The strongest contribution is a way to use ordinary solo traces to find dangerous task pairs and estimate how often they fail under a specified schedule distribution. The biggest obstacle is that the headline forecast uses timings from its own test runs and can look accurate on average while giving seriously misleading advice about which pairs to run together.

## 2. Decisions A through G

| Decision | My choice | Main reason | Strongest argument against | Confidence | What would change my mind |
|---|---|---|---|---|---|
| A · Experiment | Adopt the new design after revising L1–L3. Keep a small matched serial comparison. | All eligible pairs contribute to L1. Live requests concentrate on the runs replay cannot resolve. | The old design directly separates order effects from model randomness. | High | If the main claim becomes causal attribution of variation to order, restore a matched sample with repeated reply sets and schedules. |
| B · Paper | One paper on detecting and measuring overlap failures. Leave group search and DPOR proofs in the artifact. | The paper's pair analysis already works without the DPOR extension. The old cost claim failed its gate. | The proof for data-dependent tool effects may interest verification researchers. | High | Pursue a separate methods paper if independently checked proofs and realistic workloads show lost witnesses or an important cost advantage over strong baselines. |
| C · Host and model | Run pinned Qwen3.5-35B-A3B Q4_K_M on Kaggle, contingent on terms and restart tests. Request institute access in parallel. Replicate a smaller frozen subset on Nemotron if feasible. | The team has already run this exact configuration concurrently and recorded the traces. | Shared GPUs can change latency and behavior. Qwen passed only 18 of 28 pilot tasks, so the eligible population may be narrow. | Medium | Prefer a dedicated GPU if it fits the model, full context and concurrency and has predictable availability. Reconsider hosted models with written release rights and stable versioning. |
| D · Old sampling | Inactive under A. If retained, set a minimum per group, allocate remaining slots by size and weight back to the sampling frame. | Preserves rare mechanisms without using most of the budget on small groups. | More variance and complicated inclusion probabilities with no repeated tasks. | Medium | Use a simpler probability sample if the only goal is the overall rate or the group weights cannot be verified. |
| E · Venue | ICSE 2028 research track. Consider EMSE later if the work needs more validation or space. Skip ASE 2027. | ICSE leaves time to check the evidence. ASE closes before the planned end of collection. | Ten pages will force hard cuts. A journal can accommodate a fuller validation. | High | Choose EMSE first if the team cannot explain and defend the main results within the ICSE limit by June. |
| F · Double bookings | Separate the native calendar results, the serial failures, and the adapted full-search experiment. Also report the native aggregate with and without booking pairs. | The native search hides meetings even in serial runs. | Removing bookings altogether would discard genuine races and change the denominator. | High | Pool the interpretation only if both serial orders and a human audit show the same mechanism across categories. |
| G · Old cap | Inactive under A. If retained, keep 100 requests per search and mark incomplete searches. | Raising the cap rescued no pair in rehearsal. | A live agent might finish just above 100, especially after a refusal. | High | Raise it if an independent rehearsal finds enough additional complete searches in the 101–300 range to justify their cost. |

The [old design rehearsal](order-study-program.md#drawing-by-group-makes-the-averages-less-certain) and [Kaggle pilot](kaggle-trial-protocol.md#result) support the resource choices. The Qwen and Nemotron throughput measurements were 4.4 and 7.0 seconds per request under parallel load. The one-task difference in qualification is weak evidence of a capability difference. The estimated 46 and 74 GPU hours for 38,000 requests exclude interruptions and setup. Treat weekly quotas and session lengths as planning assumptions. The 800-request shortcut needs access to the same model and policy that produced the published runs. Continuing a hosted model's traces with a quantized local relative would be a separate experiment.

### Venue and release checks

- The [official ICSE 2028 research call](https://conf.researchr.org/track/icse-2028/icse-2028-papers) lists a **mandatory abstract on 23 June 2027 and paper on 30 June 2027**, both AoE. Replace the later community dates in the working calendar. The call allows ten main pages including appendices and two pages for references. It requires a qualified potential reviewer nomination and disclosure of generated content. Follow the section citation requirements for AI-generated text. Prepare an anonymous artifact or explain unavailable material. The [conference guidance](https://conf.researchr.org/home/icse-2028) addresses public repositories and anonymity.
- The [official ASE 2027 research call](https://conf.researchr.org/track/ase-2027/ase-2027-research-track) lists **4 March 2027 for abstracts and 10 March for papers**, AoE. Collection is planned through 14 March and checking through 18 April. There is no reason to rush.
- **Kaggle looks workable, with qualifications.** The [terms](https://www.kaggle.com/terms) preserve users' ownership of submissions under §9 and limit use to personal, internal, noncommercial purposes, with restrictions on acting for third parties. The [acceptable use policy](https://www.kaggle.com/aup) restricts resource abuse and unrelated workloads. Keep evaluation inside the notebook, keep account access individual and clarify university team use if uncertain. The [Qwen base model](https://huggingface.co/Qwen/Qwen3.5-35B-A3B) and [quantized model](https://huggingface.co/unsloth/Qwen3.5-35B-A3B-GGUF) list Apache 2.0. I found no blanket Kaggle ban on releasing the team's own offline inference outputs. That does not clear copied prompts, third-party content, identifying data or every field of a raw trace. Have a person check the exact release bundle and archive the applicable terms.
- **Do not publish NVIDIA trial replies under the terms I found.** The [Inkling model card](https://build.nvidia.com/thinkingmachines/inkling-2-small/modelcard) distinguishes the model licence from the [API trial terms](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf). Sections 1.2 and 1.4 restrict trial use, §4.2 restricts sharing generated content, and §6.3 addresses ownership. Ownership alone does not remove the sharing restriction. Ask for written permission covering past and future transcripts, public redistribution, anonymous reviewer access and published benchmark results. Do not put that response on the critical path. University counsel or the relevant rights holder should resolve any remaining ambiguity.

## 3. Three likely rejection reasons

### 1. The outcome does not support the claim about damage

The [WorkBench adapter](../src/order_study/databases.py#L120-L149) runs the benchmark's two reference programs in both orders. That is a **researcher-constructed pair judge**. The [grading projection](../src/workflow_specs/original_workbench.py#L271-L302) ignores some wording and other details. A disagreement with those two answers is useful evidence, but a person may find another answer acceptable.

Separate three questions in every table.

1. Can either serial execution of the agents reproduce both their observations and the final records?
2. Can either serial execution leave the same final records, even with different observations?
3. Would a user regard the result as a failure, given the tasks and both reference answers?

In the [Inkling pilot analysis](order-study-program.md#what-testing-them-showed), 425 of 1,130 flagged errors had the same records as a serial run. The [checks pilot](live-checks-protocol.md#result) also found that only 74% of refused runs on risky pairs were correct by the reference answers, even though all ended like a serial execution. These distinctions change the paper's conclusion.

**Cheapest action.** Make the stricter final-record outcome primary for L1's damage claim and L3. Estimate it using the planned sampled serial replays, with uncertainty from both the silent and post-news samples. Keep the observable history outcome for the solo-only forecast in L2 and label it explicitly. Two people should independently assess a stratified sample of existing cases, including accepted controls, ambiguous cases and serial failures, before seeing the detector's label. Record disagreements, adjudication and examples. If estimating prevalence from that audit, weight back to the population.

### 2. The forecast is evaluated with information from the future

[The L2 implementation](../scripts/study_together.py#L257-L283) feeds the timings of completed concurrent tests back into their predictions. Timing can reflect batching, output lengths, retries and decisions after a changed reply. Meanwhile [L1](../scripts/study_after_news.py#L75-L77) uses a [generic timing distribution](../scripts/size_order_study.py#L46-L48) fitted to earlier Nemotron runs. Neither supports a universal operational rate.

**Cheapest action.** Lock new predictions before launching the corresponding concurrent tests, using the method in section 5. Keep the timing-conditioned calculation as a diagnostic. State the timing law for L1 and show sensitivity to start offsets and server load. Use a probability model fitted only on independent calibration data if claiming a rate for a particular deployment.

### 3. The result may be a benchmark artifact with little advantage over a simple test

The [recorded study](recorded-runs.md#1-how-often) reports about 0.03% of eligible WorkBench pairs at risk, averaged over models. The 29% figure is conditional on those selected pairs and a timing model. The 0.01%–0.56% range bounds the modeled rate before resolving changed replies. It is not a confidence interval. Existence of a bad schedule and frequency under one timing law are different quantities. Even [the new runner](../scripts/study_after_news.py#L513-L531) counts a pair as at risk when a sampled forecast is positive. Use exhaustive reachability for that term or label the sampled count separately.

**Cheapest action.** On the saved traces, compare a random ranking, same application, overlapping read/write records and the full forecast under the same test budget. Use a held-out model or fresh traces to score, and report confirmed failures per 100 tested pairs, false alarms and the fraction of failures missed. If only high-risk pairs get live tests, restrict claims to those pairs and add a small sample of lower-scoring pairs for diagnosis. Show results by template and excluding calendar cases. The [cross-model check](recorded-runs.md#three-more-checks) already gives a reason to do so. For double bookings the rate drops from 20% on the models that selected the pairs to 1.2% on the others.

### What survives the literature search

I found no closer end-to-end study of predicting silent overlap failures across ordinary LLM task pairs from independent solo traces. The targeted web and arXiv search cannot establish priority. Several papers are closer to pieces of the claim than the short summary suggests.

- [TMerge](https://arxiv.org/pdf/2612.14219#page=7) already reuses model replies when reconstructed requests match. Its discussion of stochastic models separates a possible serial execution from its probability. The contribution here must be the estimation and validation of failure risk.
- [Copula](https://arxiv.org/abs/2612.00629) directly addresses the difference between preserving one run's distribution and inducing dependence across repeated runs. Cite it beside the continuation theorem.
- [Passes Alone, Fails Together](https://arxiv.org/abs/2609.25396) evaluates merged agent patches against their separate outcomes. [Augur](https://arxiv.org/abs/2609.05288) predicts view-serializability violations from database application traces. Both matter when framing the novelty of solo traces and predictive analysis.
- [CoAgent](https://arxiv.org/pdf/2606.15376#page=10) studies runtime control on deliberately conflicting pairs. [Khan](https://arxiv.org/pdf/2606.17182) includes verified prevention and concrete failures in existing agent systems. Describing it only as log detection understates the comparison.

A defensible question is whether solo traces let a tester spend a fixed budget better than a simple conflict filter, and how much of the remaining uncertainty can be resolved by continuing only when observations change.

## 4. What to cut or correct

- Cut the history of the DPOR pivot, detailed group search, server survey and unrestricted model-quality claims from the main narrative. Preserve provenance and negative results in the artifact. With the original decision cache and stated coverage assumptions the DPOR result concerns model requests. Avoid a claim about every possible caching or search policy.
- Avoid making double booking the sole opening example. In the [pilot](order-study-plan.md#4-what-we-already-know), 34 of 36 serial runs double-booked with the native search. Lead with a lost update that fails both serial comparisons. Use the calendar to teach why the controls matter. Keep the full-calendar variant explicitly adapted.
- Say “no changed tool observation” instead of “nobody could notice.” Agents can already suspect a race. Separate raw reply equality from equality after translating record IDs. Report the former first or show how the result changes without the renaming assumption. AgentDojo and τ²-bench support structural comparisons here, without the WorkBench pair judge.
- Narrow [T6 and T10](order-theory.md). T6 can establish that the exact final state is generally underdetermined after news under its available-action assumptions. Some properties may already be decided, and the policy might have no legal state-changing action left. For T10, specify exactly which draws are shared. If two replays reuse a prefix containing the same fair coin, their first draws agree with probability one. Two independent runs agree with probability one half. A proof for one run cannot by itself establish the joint law of independent repeats. The [paper statement](../paper/sections/theory.tex#L66-L77) is already narrower than the research note.
- Correct the [trial's 86% comparison](../scripts/run_live_trial.py#L232-L250). It averages the product of two solo success fractions. The second serial agent starts from a changed database. No serial success rate follows from that product. Retire “overlap halves the good results” until actual serial controls support it. Likewise 82% intercepted during replay is different from damage prevented after a live retry. Report new failures, unnecessary refusals, task completion and extra calls beside the net change.

## 5. Is the L2 margin convincing?

**No, as a general test of predictive usefulness.** A mean difference within ten percentage points can be a reasonable tolerance for a coarse estimate on a specified high-risk set if a maintainer can justify the cost of that error. It says little about whether a particular pair should be tested. At a 5% forecast, a true 14% rate falls inside that tolerance. A six-point discrepancy also lies inside it, so the draft's 43% chance of declaring equivalence at that discrepancy is not a false-positive rate.

### An exploratory check with no new requests

I used the ten selected pairs and the five fresh solo traces per task from the [Qwen trial](../runs/live-trial/live/report.json). Each solo trace kept its own response durations, and all 25 combinations per pair started together. I compared the resulting predictions with the same 103 observed events in 240 concurrent runs. The predictions use no concurrent timings in the solo row. I designed this check after seeing the outcome, so it cannot validate the new predictor.

| Timing input | Predicted | Observed minus predicted | Descriptive 95% interval for the gap | Mean absolute gap across pairs | Brier score |
|---|---:|---:|---:|---:|---:|
| Original generic distribution | 23.3% | +19.6 pp | −1.3 to +40.6 pp | 26.9 pp | 0.234 |
| Fresh solo durations | 42.0% | +0.9 pp | −14.1 to +15.9 pp | 15.0 pp | 0.158 |
| Concurrent test durations | 36.9% | +6.0 pp | −2.6 to +14.7 pp | 8.7 pp | 0.135 |

The observed rate was 42.9%. The interval uses the original paired t convention across ten pairs. Shared templates and a single session limit the independence assumption. The Brier score is average squared error against binary outcomes, with lower values better. Pair gaps include sampling noise. Project management tasks 3 and 40 had a 100% solo forecast and 14 failures in 24 trials. Customer relationship tasks 70 and 9 had a 20% forecast and 12 in 24. The errors partly cancel. **The good average does not establish good pair predictions.** All three comparisons remain inconclusive by the original interval rule.

### My proposed redesign

1. **Make L2 prospective.** Choose the pairs with the discovery runs. Freeze the pairing algorithm, timing model, baselines and analysis. On fresh solo runs keep latency attached to each trace and commit the resulting forecasts before any test outcomes are seen. Repeat pairs across sessions under matched load. Record interruptions and failed attempts. Keep test-time replay secondary.
2. **Use the right denominator.** [L1](../scripts/study_after_news.py#L159-L193) uses successful solo combinations for tasks with at least one observed success. L2 includes unsuccessful solo draws in its denominator as zero events. The two rates answer different questions. Publish both definitions. Avoid treating cross-products of reused traces as independent observations.
3. **Test useful predictions.** Report each pair, mean bias, a proper score such as Brier against a constant risk estimated on separate data and the generic timing baseline, and detection yield at fixed budget. Use some moderate-risk pairs when feasible. Keep the no-repeated-task and template limits. Do not claim out-of-sample calibration on ordinary pairs from a high-risk subset.
4. **Keep the margin subordinate to the decision.** If no practical tolerance can be defended, make estimation and predictive scores primary. For a justified margin, declare equivalence only when the adjusted interval is entirely inside it, a material miss only when entirely outside on one side, and otherwise inconclusive. Excluding zero and having a point estimate beyond the margin is insufficient. Preserve the planned multiplicity correction if L2 and L3 are both confirmatory. Report the L1 fixed-benchmark uncertainty separately from template sensitivity. The [interval check](order-study-program.md#is-the-rate-right) saw only 85% coverage in its worst 1,000-continuation scenario.
5. **Budget for 1,000 concurrent runs and 1,200 solo runs** if available, favoring up to 20 distinct eligible pairs over additional repetitions on very few pairs. Using the [draft's request costs](order-study-rules-draft.md#what-it-costs), this is roughly 15,300 L2 requests versus 8,600, or 44,700 for the full design versus 38,000 before any additional controls. Reallocate some non-WorkBench runs for real serial controls. Do not promise that doubling the budget will reliably establish a five-point margin.

In an illustrative simulation of 20,000 studies per size I fixed the ten pilot pairs, treated the five fresh traces per task as the entire population and assumed perfect population forecasts. For 600 concurrent and 600 solo runs the nominal 95% interval fit inside ±5 points in 18% of simulations. At 1,000 and 1,200 the share was 53%, or 94% for ±7.5 points. With a 97.5% interval those latter shares were 36% and 86%. This favorable scenario omits new tasks, session dependence and drift. It does not justify choosing 7.5 points or transferring the [draft's 97–99% calculation](../scripts/size_forecast_again.py) to a different predictor. Check operating characteristics at both boundaries, with pair-specific biases and with session effects, before freezing.

## 6. Proposed sequence through 17 January 2027

**Human required** means a student or supervisor must make or verify the decision. Automation may assist. The dates below are proposed work windows.

| When | Owner | Deliverable |
|---|---|---|
| 28–30 December | **Human required** | Agree on one claim, the intended tester decision and the three outcome definitions. Assign a proof reader, an independent analyst and two case readers. Request institute GPU access and written guidance on output release. |
| 31 December–3 January | **Human required** | Read TMerge, Copula and the closest empirical comparisons. Check T5–T7 and T10 line by line, including stopping limits, simultaneous calls, ID changes and shared randomness. Check T9 if retained. Hand-trace one failure, one safe case and a misleading calendar case. |
| 4–6 January | **Human required** | Independently label pilot examples and controls, reconcile disagreements and freeze the rubric. Verify the pair judge against actual task wording and both serial reference answers. Keep the planned main-study audit separate. |
| 7–10 January | Automation plus **human statistical review** | Implement the prospective timing baseline, serial controls, fixed-budget comparisons and explicit denominators. Repeat sizing under independent timings and dependence across sessions. Have a second person reproduce the key counts without the original analysis functions. |
| 11–13 January | Automation plus **human release review** | Rehearse the full runner with a stand-in across forced session interruptions. Compare restored and uninterrupted histories, seeds, tool versions, pair IDs and counts. Verify the redacted release package and reserve a fallback host. |
| 14–16 January | **Human required** | Review a mock results table, including what would count as failure. Resolve the margin, number of models, minimum eligible pairs, incomplete-run rules, budget and fallback. Align stale checklist items with the chosen design only after approval. |
| 17 January | **Human required** | Sign off or defer. Timestamp the frozen protocol, code, seed, model hashes, judge, exclusions and analysis before the first main request. Preserve a double-anonymous review route. Keep pilots separate and log subsequent deviations. |

## 7. Questions for the supervisor

1. Which engineering decision should improve, and how much forecast error changes that decision?
2. Which failures would we defend as user harm if a serial agent can leave the same records or the two instructions conflict?
3. Would a matched serial comparison and independent case audit be more valuable than a third live model? Which resource can the institute guarantee?
4. Who will take responsibility for checking the proofs, independently reproducing the numbers and verifying the output release rights and AI disclosures?
5. If the prospective forecast fails to beat the cheap baseline, is a carefully bounded measurement paper still worth submitting, and who can satisfy ICSE's reviewer nomination requirement?

## 8. Where I differ from the previous recommendation

I agree with [the earlier recommendation](team-decisions.md) on the main topic, host to try first, target venue and separate calendar reporting. I would **not freeze the draft as written**. The prospective test, serial comparison and human verification matter more than increasing the number of live runs on unchanged rules. I would keep DPOR out of the main text entirely if the group results are cut, prioritize one reliable model and a smaller replication, and pursue institute access alongside the NVIDIA request. If the older design returns, I would use a minimum per group and retain the 100-request cap. I would also move the team's internal deadline forward to match the official ICSE dates.

---

## Reproducing the exploratory calculation

<details>
<summary>Check the numbers without private logs</summary>

The following is the complete derived event table for the new timing check. The strings follow the order of the ten pairs in the [trial report](../runs/live-trial/live/report.json). Within a string the five groups correspond to the first task's fresh draws 1000–1004. Each group's five digits correspond to the second task's draws in the same order. A one denotes a predicted silent error. An unsuccessful solo draw contributes zero. No generated text is included.

Run the block from the repository root using Python with NumPy and SciPy. I used Python 3.12.13, NumPy 2.5.5 and SciPy 1.18.1. The first three rows printed are the forecast, gap, lower and upper limits, mean absolute pair gap and Brier score, in fractions. The remaining rows show the simulated fraction declaring equivalence for margins of 5, 7.5 and 10 points respectively.

```python
import json
from pathlib import Path
import numpy as np
from scipy.stats import t

cells = [
    "11111 11111 00000 11111 11111",
    "11111 11111 11111 11111 00010",
    "11111 11111 11111 11111 11111",
    "00000 00000 00000 11000 11000",
    "00100 00100 00100 00100 00100",
    "00100 00000 11111 11111 11111",
    "00000 00000 00101 00000 00000",
    "00011 00011 00000 00011 01000",
    "00000 00000 00000 00000 00000",
    "00000 00000 00000 00010 11110",
]
pairs = json.loads(Path("runs/live-trial/live/report.json").read_text())["pairs"]
assert [r["errors"] for r in pairs] == [23, 20, 14, 4, 0, 21, 0, 8, 1, 12]
assert all(r["runs"] == 24 for r in pairs)
tables = np.array([[list(map(int, row)) for row in s.split()] for s in cells], float)
p = tables.mean((1, 2))
y = np.array([r["errors"] / r["runs"] for r in pairs])
k = len(pairs)
for q in (np.array([r["forecast_without_their_times"] for r in pairs]),
          p, np.array([r["forecast"] for r in pairs])):
    d = y - q
    h = t.ppf(.975, k-1) * d.std(ddof=1) / np.sqrt(k)
    brier = (y * (1-q)**2 + (1-y) * q**2).mean()
    print(q.mean(), d.mean(), d.mean()-h, d.mean()+h, abs(d).mean(), brier)

rng = np.random.default_rng(27012027)
for concurrent, solo in [(600, 600), (900, 900), (1000, 1200), (1200, 1200)]:
    n, m = concurrent // k, solo // (2*k)
    a, b = rng.multinomial(m, np.full(5, .2), size=(2, 20000, k))
    pred = np.einsum("tpi,pij,tpj->tp", a, tables, b) / m**2
    gaps = rng.binomial(n, p, size=(20000, k)) / n - pred
    for level in (.95, .975):
        h = t.ppf((1+level)/2, k-1) * gaps.std(1, ddof=1) / np.sqrt(k)
        inside = abs(gaps.mean(1)) + h
        print(concurrent, solo, level,
              [float(((inside < mgn) & (pred.mean(1) >= .05)).mean())
               for mgn in (.05, .075, .10)])
```

The simulation resamples the two sets of five traces separately and then crosses them. The simulated live counts are independent binomials at the fixed population probabilities. The 97.5% rows illustrate the draft's stricter interval requirement without simulating a joint L3 decision.

</details>

<details>
<summary>Rebuild the event table on the machine with the private trial logs</summary>

The first calculation used the project scheduler with each trace's own model times. A second calculation sorted the raw calls by cumulative response time. Both gave the same ten forecasts. Adding a fixed 50 ms per tool or reversing tie priority also left those ten predictions unchanged. The second calculation below needs the original WorkBench installation and local Qwen logs. Run from the repository root with `PYTHONHASHSEED=0 PYTHONPATH=src:scripts .venv/bin/python`. It uses the existing tools and judge, so agreement does not validate those components. It compares exact reply text and is specific to these ten pairs.

```python
from collections import defaultdict
from pathlib import Path
import hashlib
import json
from order_study.databases import database

base = Path("runs/live-trial/live")
report = json.loads((base / "report.json").read_text())
log = base / "replies.jsonl"
assert hashlib.sha256(log.read_bytes()).hexdigest() == report["sha256"][log.name]
source = database("workbench")
messages = defaultdict(list)
for line in log.read_text().splitlines():
    msg = json.loads(line)
    if 1000 <= msg["draw"] < 1005:
        messages[msg["agent"], msg["draw"]].append(msg)
assert len(messages) == 100

def solo(task, draw):
    state, events, elapsed = {}, [], 0
    for pos, msg in enumerate(messages[task, draw]):
        assert msg["position"] == pos
        elapsed += msg["ms"]
        for call in msg["message"].get("tool_calls") or []:
            fn = call["function"]
            args = fn["arguments"]
            if isinstance(args, str):
                args = json.loads(args or "{}")
            reply = source.tools.call(state, fn["name"], args)
            events.append((elapsed, fn["name"], args, reply.text))
            state = reply.changed
    return events, source.done(task, "", [], state)

def replay(events):
    state = {}
    for _, name, args, original in events:
        reply = source.tools.call(state, name, args)
        if reply.text != original:
            return None
        state = reply.changed
    return source.result(state)

for pair in report["pairs"]:
    judge = source.judge(*pair["tasks"])
    left, right = [[solo(task, i) for i in range(1000, 1005)] for task in pair["tasks"]]
    rows = []
    for a, ok_a in left:
        row = ""
        for b, ok_b in right:
            end = replay(sorted(a + b, key=lambda step: step[0]))
            bad = (ok_a and ok_b and end is not None and not judge(end, [], [], {})
                   and end not in (replay(a + b), replay(b + a)))
            row += str(int(bad))
        rows.append(row)
    print(" ".join(rows))
```

</details>
