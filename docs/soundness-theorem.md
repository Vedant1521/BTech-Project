# Formal Soundness Theorems & Proof Sketches (P0.6)

## Definitions & Setting

Let $W = (S, s_0, A, \text{en}, \text{step}, M, B)$ be a finite-branching, bounded-depth concurrent multi-agent workflow over actor set $\mathcal{P}$, where:
- Each global state $s \in S$ tracks domain state, transport queues / pending tool calls, per-actor local history, and monitor state;
- Each concrete transition $e = (p, a, \text{ctx})$ executes only when $e \in \text{en}(s)$ and deterministically yields `(s', obs, viols, fp)` up to bound $B \ge 0$;
- $M(E)$ is the set of safety violation signatures observed along execution trace $E$.

Write $E \simeq_M E'$ if $E$ and $E'$ differ by adjacent swaps preserving $M(E) = M(E')$ and all agent-visible per-recipient observations.

---

## Theorem 1 — Soundness of Certified Swap Independence (Claim b)

Let `certify_swap(D, e1, e2)` return `certified=True` over a finite state domain $D$ containing all reachable local variable/guard configurations relevant to $(e_1, e_2)$ where $p(e_1) \ne p(e_2)$ and every step in $D$ has `instrumented=True`. Then for any reachable state $s \in D$:
1. **Mutual co-enabledness symmetry (Check 1 & Disabled-Partner Guard):** If $e_1, e_2 \in \text{en}(s)$, both orders $e_1 \cdot e_2$ and $e_2 \cdot e_1$ succeed; if one is enabled and the other disabled at $s$, firing the enabled action never enables the disabled partner (`disabled_partner_became_enabled` rejection prevents hidden delayed races).
2. **Joint state & bound confluence (Check 2 & Check 5):** $\text{canon}(\text{step}(s, e_1 \cdot e_2)) = \text{canon}(\text{step}(s, e_2 \cdot e_1))$ and equal enabled action sets and remaining depth bounds at the diamond join.
3. **Per-recipient observational equivalence (Check 3):** Grouping ordered messages per recipient yields $\text{obs}(e_1 \cdot e_2)|_r = \text{obs}(e_2 \cdot e_1)|_r$ for every agent/channel $r$.
4. **Safety monitor invariance (Check 4):** Persistent and transient monitor emissions satisfy $M(e_1 \cdot e_2) = M(e_2 \cdot e_1)$.
5. **Intermediate guard symmetry (Indirect-Disable Lemma):** Let $E_0 = \text{en}(s) \setminus \{e_1, e_2\}$, $E_1 = \text{en}(\text{step}(s, e_1)) \setminus \{e_2\}$, $E_2 = \text{en}(\text{step}(s, e_2)) \setminus \{e_1\}$, and $E_{12} = \text{en}(\text{step}(s, e_1 \cdot e_2)) \setminus \{e_1, e_2\}$. Because `(E_1 - E_0) \subseteq E_{12}`, `(E_2 - E_0) \subseteq E_{12}`, `(E_0 - E_1) = (E_2 - E_{12})`, and `(E_0 - E_2) = (E_1 - E_{12})`, no transient third-party action $c$ enabled in the middle state can be silently disabled before both complete, and no third-party disabling asymmetry occurs.

**Proof Sketch (Operation-Template Micro-Domain Bridge):**  
For parameterized schemas $(T_1, T_2)$ with entity argument sets $\text{args}_1, \text{args}_2$, instantiating $D$ with $k \le 2$ representative entities plus bystander readers enumerates all possible alias patterns ($\text{args}_1 \cap \text{args}_2 = \emptyset$ vs $\neq \emptyset$). Provided third-actor `guard_reads`, `monitor_reads`, and `globs` outside $\text{args}_1 \cup \text{args}_2$ remain tracked as dependent in runtime DPOR (and opaque/unparsed effects retain `instrumented=False`), micro-domain certification lifts soundly to $N$-actor compositions via induction on trace length without $O(2^N)$ cold BFS. $\square$

---

## Theorem 2 — Bounded Violation-Set Preservation Under DPOR Explorers (Claim a)

Given any sound independence relation $I$ over bounded deterministic transitions (specifically: static coarse R/W, complete fine-grained field R/W with `guard_reads`/`monitor_reads`/`globs`/`deliveries`, Theorem 1 certified pairs, Aronis observer-deferred write-write equivalence `ODPOR_OBSERVERS`, or shifted context-sensitive `ALBERT_ODPOR_CS_OB`), every execution mode returns the exact bounded violation signature set matching exhaustive DFS up to depth $B$:
$$\text{Sigs}(\text{Explore}(W, B, m)) = \text{Sigs}(\text{Exhaustive}(W, B)).$$

**Proof Sketch:**
1. *Wakeup-Tree Optimal-DPOR & Source-DPOR* follow Flanagan–Godefroid (POPL 2005) and Abdulla et al. (JACM 2017): any trace $E$ encountering a non-commuting pair $(e_i, e_k)$ with minimal initials $I(\text{notdep}(i, E))$ inserts an unmet wakeup witness at prefix $s_i$ (or a backtracking choice in Source/Persistent sets).
2. *Disabled-sibling & truncation handling*: If firing $e$ at $s$ disables another awake sibling $e' \in \text{en}(s) \setminus \text{en}(s')$, the explorer directly enqueues $e'$ at $s$ so both conflict winners execute; when `remaining == 0` with $\text{en}(s) \ne \emptyset$ or cutoff reopening applies, untried non-sleeping alternatives at ancestors are reopened to preserve completeness under finite depth bounds.
3. *Observer-deferred write-write soundness (`ODPOR_OBSERVERS`)*: Pure write-write overlaps with disjoint reads/guards/monitors/deliveries are deferred only while `complete_rw` and `not truncated` hold. Whenever a downstream observer $e_k$ reads or globs any shared written key in $W_i \cap W_j$, `_race_detect` injects the reversed witness `[notdep(i, E[:j+1])] · e_i` with `force_awake = {e_i}` so $e_i$ runs after $e_j$ regardless of prior sleep membership.
4. *Shifted context-sensitive check (`ALBERT_ODPOR_CS_OB`)*: Whenever syntactic R/W conflicts on $(e_i, e_k)$ with non-empty `notdep(i, E[:k])`, 2-step probing validates $I_{cs}$ not only at $s_i$ but also after executing non-dependent middle events `notdep(i, E[:k])`, ruling out unsound pruning when an intervening event activates a conditional read of $W_i$. $\square$

---

## Stated Assumptions & Empirical Bounds

- **Assumptions:** Finite action set per reachable state; deterministic tool handlers & replay banks; fixed bound $B$; truthful `instrumented=False` flagging for un-audited side effects.
- **Empirical Verification (Step 4, 2026-12-14), covering the sleep-set search only (see the correction below):** 10,000 random workflows (2,538 buggy instances; 115,379 exhaustive schedules) with 0/10,000 mismatches across all 6 sound modes ($\le 0.118\%$ 95% upper miss bound over buggy instances); 7/7 explorer/certifier mutants killed cleanly.

---

## Correction — 24 December 2026

**The implementation did not satisfy Theorem 2, and the 10,000-seed check could not show it.** `InferredFootprintWorkflow` sends every mode to a plain sleep-set search. Rerunning those seeds at `188f850` gives the published schedule counts and uses no race detection and no wakeup node.

Random workflows with hand-written footprints do reach that code. Of 10,000 workflows of each kind, the original explorer missed a violation in:

| Agents | Original | Fixed |
| --- | --- | --- |
| One call at a time | 23 | 0 |
| Several calls open at once | 1,131 | 0 |
| As above with declared separate calls, runs cut 1–3 steps short | 51 | 0 |

**What was missing**

1. **Steps of one agent are not always ordered.** A reply can contain several tool calls, whose steps can then run in any order. They now race like steps of different agents. They count as independent only if the workflow declares that open calls meet only through their footprints (`separate_calls`) and the footprints do not conflict. Otherwise both orders are tried.
2. **A blocked step is not in the trace, so its races are not seen.** At a deadlock, the wakeup-tree modes now reopen the untried alternatives, as the persistent and source modes already did.
3. **A guard can be closed and opened again.** The later step must also be tried before the step that closed the guard.
4. **Deferred write order (observer modes).** A blocked guard counts as a reader. A write stays asleep past another write only if their order really was deferred, and it wakes up when the sequence being added contains a reader.
5. **A branch whose planned steps are blocked must still run something.** Otherwise, a request to reopen it is lost.

**Status.** The proof sketch above does not cover points 1, 3 and 5. They are tested, not proved. The random workflows have at most six steps and three agents.

**Update, 25 December 2026.** For agents that make one call at a time and cannot block each other, points 1 to 5 do not arise. [dpor-for-tool-calls.md](dpor-for-tool-calls.md) proves four modes complete for them. It also shows that the textbook argument, which step 1 of the sketch relies on, has a gap for tool calls, and closes it. Records: [`runs/soundness-2026-12-24/`](../runs/soundness-2026-12-24/).
