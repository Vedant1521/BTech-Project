# Measuring the revised explorer

Run these PowerShell commands from the repository root. Use `runs/verification-20261208` as the previous baseline and save new results in a fresh directory. A missing violation invalidates the coverage and speed claim for that case.

## 1. Record the environment

```powershell
$runDir = Join-Path 'runs' ('verification-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $runDir -ErrorAction Stop | Out-Null
python --version
git --version
git rev-parse HEAD | Out-File "$runDir/revision.txt"
git status --short | Out-File "$runDir/worktree.txt"
python -m pip freeze | Out-File "$runDir/packages.txt"
git -C PASC rev-parse HEAD
git -C sieve rev-parse HEAD
```

Use the same machine, Python environment, power settings and fixture revisions for every comparison. Record the exact worktree if it contains uncommitted code. The previous environment used Python 3.12.7 with pytest 9.1.1, FastAPI 0.135.3, httpx 0.27.0 and groq 0.37.1. On a fresh environment install these before running the full suite. The focused soundness stress command needs only Python and the repository.

On a fresh checkout, populate the two absent artifact directories with the revisions used here. Existing checkouts can be verified with the commands above.

```powershell
git clone https://github.com/hasenoz/PASC.git PASC
git -C PASC checkout --detach ae1ee633e91cdf3716bb6bfc809a54df0977486e
git clone https://github.com/sieve-project/sieve.git sieve
git -C sieve checkout --detach 763cd38e3305e7e3ad2a4bef67e812d141bdf8e8
```

## 2. Check coverage before comparing speed

```powershell
python -m unittest discover -s tests -v 2>&1 | Tee-Object "$runDir/tests.txt"
if ($LASTEXITCODE) { throw 'Regression suite failed' }
python scripts/run_soundness_stress.py --seeds 3000 | Tee-Object "$runDir/stress.json"
if ($LASTEXITCODE) { throw 'Coverage mismatch; inspect failures in stress.json' }
```

The Source regression covers seeds 493, 752, 1329, 1392, 1901 and 2712. A separate mutation that erases all inferred dependencies must trigger a coverage error. The stress run compares independent exhaustive DFS, footprint-free BFS, inferred field reduction and certified reduction. Report the number of buggy instances alongside the total number of seeds.

Check the experimental Source scheduler on exactly the original corpus, then extend the range. Both runs must exit successfully with `failed_instances = 0` and an empty `failures` list. The original 3,000-seed reference found 787 buggy instances across 35,070 schedules.

```powershell
python scripts/run_soundness_stress.py --seeds 3000 --experimental-source | Tee-Object "$runDir/source-experimental.json"
if ($LASTEXITCODE) { throw 'Source lost coverage on the original corpus' }
python scripts/run_soundness_stress.py --seeds 10000 --experimental-source | Tee-Object "$runDir/source-10000.json"
if ($LASTEXITCODE) { throw 'Source lost coverage on the extended corpus' }
```

Print the matched 3,000-seed comparison. Check the failure column first. The
stress runner excludes failed explorations from reduced schedule totals.

```powershell
foreach ($dir in @('runs/verification-20261208', $runDir)) {
    $r = Get-Content (Join-Path $dir 'source-experimental.json') -Raw | ConvertFrom-Json
    [pscustomobject]@{
        Run = $dir
        Seeds = $r.seeds
        Buggy = $r.totals.buggy_instances
        Failed = $r.failed_instances
        ExhaustiveSchedules = $r.totals.reference_schedules
        SourceFieldSchedules = $r.totals.field_rw_dpor_schedules
    }
}
```

## 3. Measure offline cost

```powershell
python scripts/run_m06_reference.py | Tee-Object "$runDir/reference.txt"
if ($LASTEXITCODE) { throw 'Reference failed' }
python scripts/run_derived.py | Tee-Object "$runDir/inferred.txt"
if ($LASTEXITCODE) { throw 'Dependency comparison failed' }
foreach ($rep in 1..5) {
    python scripts/run_m13_m14_confirmatory.py | Tee-Object "$runDir/heldout-$rep.txt"
    if ($LASTEXITCODE) { throw "Held-out run $rep failed" }
    foreach ($scheduler in $(if ($rep % 2) { 'sleep','source' } else { 'source','sleep' })) {
        python scripts/run_real_systems.py --scheduler $scheduler | Tee-Object "$runDir/backends-$scheduler-$rep.txt"
        if ($LASTEXITCODE) { throw "Backend run $rep failed for $scheduler" }
    }
}
```

Check for three legal unchecked routing orders and one stale publication. On every completed held-out case require zero missing and zero unexpected signatures for each audited method. The deliberately lossy comparison and explicit timeout control have different purposes. On each backend check the signature deltas against exhaustive prefix replay. A standalone stateless result has no audit until this comparison succeeds.

For each case and method report the five raw times and their median. Record the exhaustive and reduced schedule counts, tool calls, peak search memory where available, oracle audit time, and cold total including inference or certification. Use `1 - reduced_schedules / exhaustive_schedules` for schedule reduction and `exhaustive_ms / cold_total_ms` for end-to-end speedup. In M13 the search column excludes the mandatory audit and cold total includes it. Report BFS timing as an alternative on hashable states. Compare shared advisory writes, the independent shard batch, and the all-contended control individually. Sleep sets can execute more prefixes even when completed schedule counts fall. Retain slower cases. The protocol's practical threshold is at least 25% fewer schedules and lower total time. The split between reading review evidence and applying a Git decision changes the legal schedules. Compare methods on the new model in the same run.

## 4. Run the optional live experiment

This stage uses provider credentials and billable requests. Use a provider's exact returned model identifier as the pin. A missing or different model identity on a successful decision aborts the run. Configure the requested provider key in the environment or local ignored `.env`. For example, with a Groq account serving the indicated model:

```powershell
python scripts/run_m17_live_agents.py --track real --decision-contract arguments --providers groq --groq-model openai/gpt-oss-120b --draws 3 --repeats 5 --seed 20261208 --output-dir "$runDir/live-groq-arguments"
if ($LASTEXITCODE) { throw 'Live run incomplete' }
```

For Gemini, substitute `--providers gemini --gemini-model <exact-model-id>` and use a fresh output directory. Keep the report and banks together. An interrupted provider run leaves `progress_<provider>.json` with the active family and completed family rows. Use `--decision-contract names` in a separate directory to repeat the previous two-tool experiment. Each contract run incurs its own provider charges.

The real track uses one task each for SQLite maintenance, Git test review, HTTP storage cutover, and a PASC-derived file handoff. The reviewed agent receives actual tool results. Peer actions are bounded drivers. The Git repository is a generated fixture, the Kubernetes-style service runs locally, and the PASC task adapts a recorded Open Library trajectory. Each provider receives 80 direct calls at the default repeat count, plus calls for the sampled policy banks. These are new experiments.

Inspect `m17_live_report.json` in the output directory.

- For each contract, `draws_with_violation` counts frozen policies with at least one reachable violation out of the requested draws. Check `audit = matched_exhaustive` for every draw. Compare `collection_ms`, warm `exhaustive_ms`, warm `reduced_ms`, tool calls and prefix replays. Collection uses the exhaustive pass to populate the bank before either measured replay.
- In rich-contract draws, inspect `reuse.missed` and `reuse.inapplicable` for the strict replay of the minimal-contract actor schedules. Recall is undefined for a bug-free rich contract. Report model- and draw-specific counts.
- For each arm report successful direct calls and excluded responses. Compare between-order disagreement with `noise_ab` and `noise_ba` from same-order repeats. Five calls per arm produce 25 overlapping comparisons. The conditional bootstrap interval resamples the calls.
- In the arguments experiment, compare `delta` (tool and validated target) with `name_only_delta` (tool alone) on the same calls. Read `arms[0]` as minimal and `arms[1]` as rich. Inspect `paired_disagreement_95` for the number of non-overlapping response pairs, discordant pairs and Wilson interval in each arm. A stable policy can still yield 0 or 1. A change from the historical names run also includes the change in the tool schemas.
- Report the four family effects separately for each provider. The two-sided sign-flip test gives equal weight to each family. With four families its smallest attainable two-sided p-value is 0.125. Each family contains one independent task, so its population interval is unavailable. The per-family secondary p-values include a four-comparison Bonferroni adjustment. More repeats refine within-task noise estimates.
