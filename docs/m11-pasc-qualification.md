# M11 qualification of the PASC Open Library trace

7 December 2026 · pinned Git release `ae1ee633e91cdf3716bb6bfc809a54df0977486e` · Figure 2 shared-workspace run · offline

**Admission decision.** Use this case as native evidence that one worker received another worker's tool result. The observation can be regenerated from the producer's archived output. The reversed delivery order qualifies as an **adapted transport experiment**. The full native two-order task fails admission for bounded violation coverage and schedule-suite reuse. The public snapshot lacks the live workspace and policy inputs required to follow the alternate continuation. [M11 review output](milestones.md#m11-qualify-an-external-workflow) · [Pinned Figure 2 artifact](https://github.com/hasenoz/PASC/tree/ae1ee633e91cdf3716bb6bfc809a54df0977486e/FINAL_results/figure_2/figure_2_example_traj_pasc)

## Native actors, start and first observations

- The artifact identifies the benchmark task as `internetarchive/openlibrary@5069b09`. The orchestrator recorded the starting Git tree at `facafbe7339ca48a33e0d07e089e99b2cf6235df`. Two workers, `agent_0` and `agent_1`, share one environment. Each queries its model outside the lock. Once a worker acquires the shared lock, its complete shell-action batch and auto-commit execute together. Digest publication happens afterward. The next worker samples the peer feed before its query. [Worker step](https://github.com/hasenoz/PASC/blob/ae1ee633e91cdf3716bb6bfc809a54df0977486e/pasc/gitops/agent.py#L439-L466) · [Shared lock and bookmark reads](https://github.com/hasenoz/PASC/blob/ae1ee633e91cdf3716bb6bfc809a54df0977486e/pasc/gitops/workspace.py#L94-L146)
- Log line 11 records `agent_0`'s first commit, `75c42352`. Message 3 in `agent_1`'s trajectory contains that commit in its feed. Its next recorded tool observation, message 5, contains return code 123. Line 17 records publication of a 219-byte digest. At line 22, `agent_0` receives that digest in a 287-byte block attached to a tool observation, message 8. Log lines are one-based and trajectory indices are zero-based. [Orchestrator log](https://github.com/hasenoz/PASC/blob/ae1ee633e91cdf3716bb6bfc809a54df0977486e/FINAL_results/figure_2/figure_2_example_traj_pasc/orchestrator.log#L6-L22)
- The return code is a tool failure visible at this prefix. The paper's task property concerns preserving Booknotes records while retaining Bookshelves' delete-on-conflict behavior. Message 74 in `agent_0`'s trajectory contains a later peer-selected two-test pass. The authors report that the final team patch passed the hidden tests. Our offline check stops at the feed and does not execute the hidden evaluator. Both agents submitted and the merge report records six commits and a common final head, `43655f12`. [Paper, Figure 2](https://drops.dagstuhl.de/storage/00lipics/lipics-vol394-esem2026/LIPIcs.ESEM.2026.18/LIPIcs.ESEM.2026.18.pdf#page=9) · [Merge report](https://github.com/hasenoz/PASC/blob/ae1ee633e91cdf3716bb6bfc809a54df0977486e/FINAL_results/figure_2/figure_2_example_traj_pasc/merge_report.json)

## Replay boundary and adaptation ledger

| Evidence | Starting conditions and change | Measured observable |
| --- | --- | --- |
| Native recorded prefix | Read the two trajectories and the log at the pin. Regenerate the digest from the producer's tool output with PASC's extractor, board and peer-feed builder. Compare against the recipient's archived block and the logged byte lengths. | All 287 bytes matched. SHA-256 `7d2bad2f914c00feff469b625348edff742c192d0715d315d22a3469aaff275f`. |
| Adapted pair | Start both arms with the same empty digest slot and deduplication state. Keep both original worker identities and the observed producer payload. Hold status and commit updates absent in this digest-only cut. Swap publication with the viewer's first feed sample. Then sample twice more. | Publish first gave 287, 0, 0 bytes. Sample first gave 0, 287, 0. The same observation moved one query later. |
| Full native task | A second scheduler could order ready workers differently under the lock. The archive gives one realized order. Its final run-state JSON persists agent status and patches. It omits the live Docker filesystem, tracker bookmarks, volatile digest board and a frozen continuation for an unseen model request. | No paired native task verdict, new violation signature, DPOR coverage denominator or old-suite retention fraction can be assigned. |

The adaptation adds no role, response field or defect. It replaces shell work, commit lookup and model continuation with a fixed observed producer result and a no-new-commits input at this boundary. Its three feed reads measure delivery timing. Native end-to-end admission would require a restorable pre-fork workspace, worker and feed state, two legal continuations with their full recipient inputs, and an independent task-property check in both. [Feed sampling and deduplication](https://github.com/hasenoz/PASC/blob/ae1ee633e91cdf3716bb6bfc809a54df0977486e/pasc/gitops/peer_activity.py#L138-L160) · [Persisted state](https://github.com/hasenoz/PASC/blob/ae1ee633e91cdf3716bb6bfc809a54df0977486e/pasc/gitops/run_state.py#L101-L125)

## Reproduce

From this BTech repository, pass the path of a PASC checkout to the qualification script. An existing byte-exact checkout or extracted subset works offline. If you need the inputs, this example creates a sparse checkout **beside** the BTech repository. Use a new destination and retain Git's original line endings.

```sh
git clone -c core.autocrlf=false --filter=blob:none --sparse https://github.com/hasenoz/PASC.git ../pasc-figure2
git -C ../pasc-figure2 sparse-checkout set pasc/gitops FINAL_results/figure_2/figure_2_example_traj_pasc
git -C ../pasc-figure2 checkout --detach ae1ee633e91cdf3716bb6bfc809a54df0977486e
python -B scripts/run_m11_pasc_qualification.py ../pasc-figure2
```

The script verifies all 15 input Git blob IDs before loading the three standard-library feed modules, checks the recorded order and raises on a byte mismatch. It executes no trajectory commands. PASC's authors license the code under MIT and the evaluation outputs and documentation under CC BY 4.0. Benchmark materials retain their source terms. This check uses the GitHub pin. File equivalence with the linked Zenodo deposit remains unverified. [Qualification script](../scripts/run_m11_pasc_qualification.py) · [PASC authors and license](https://github.com/hasenoz/PASC/blob/ae1ee633e91cdf3716bb6bfc809a54df0977486e/README.md#L434-L445) · [Benchmark card](https://huggingface.co/datasets/ScaleAI/SWE-bench_Pro/blob/2d52cb3df914a3fcf80c7f66738b3a88ae37fc50/README.md#L245-L249) · [Registered deposit](https://doi.org/10.5281/zenodo.20276750)
