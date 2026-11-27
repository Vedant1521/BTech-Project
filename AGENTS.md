# AGENTS.md

Instructions for AI coding and research agents working in this repository.

## Project Context

This repository houses the BTech research project investigating **Dynamic Partial-Order Reduction (DPOR) for concurrent multi-agent LLM workflows** — specifically studying which agent-visible tool responses make execution order matter and when DPOR preserves concurrency bug detection while reducing explored schedules.

- Read [`docs/first-paper-roadmap.md`](docs/first-paper-roadmap.md) for the five-iteration milestone plan and starter example.
- Read [`docs/plan.md`](docs/plan.md) for the full technical design, research questions (`RQ1`–`RQ4`), baselines, and correctness obligations.

## Repository Structure

- `docs/` — Research planning documents (`plan.md`, `first-paper-roadmap.md`). Keep these two files in the same directory so their relative cross-links stay intact.
- `README.md` — High-level project overview and entry point.
- `AGENTS.md` — Repository-wide conventions and guardrails for agents.

## Engineering & Research Guardrails

When adding code, fixtures, experiments, or documentation to this repo, follow the design constraints established in `docs/plan.md`:

1. **Exhaustive ground truth first:** For small finite workflows, validate against a separately written exhaustive enumerator so scheduler bugs cannot mask missing witnesses.
2. **Sound independence rules:** Only admit an adjacent swap rule between actions from different agents when both orders preserve enabledness, modeled business/agent/transport state, per-recipient observations, future choices, and safety monitor state over the declared domain. Keep unknown or uninstrumented effects conservatively ordered.
3. **Matched baselines:** When comparing exhaustive search, static/read-write DPOR, observer-aware DPOR, proposed rules, and ranking heuristics (including Jev), match fixtures, tool versions, response banks, legal schedules, depth bounds, and models.
4. **Replay fidelity:** Snapshot full execution inputs (business state, ordered inboxes, tool schemas/versions, policy/model settings, logical clock, and RNG state). Verify restored uninterrupted runs against originals before comparing branch forks.
5. **Clear evidence separation:** Explicitly separate scripted/fixed-call replay, bounded observation-dependent policies, and live LLM continuations; label native, adapted, and synthetic workflows separately; never leak post-fork labels, bug IDs, or future responses into ranker inputs.
6. **Clean commits & safety:** Never commit API keys, tokens, credentials, or large unpinned binary artifacts. Run relevant local checks/tests before committing.
