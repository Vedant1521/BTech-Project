# AGENTS.md

Instructions for AI coding and research agents working in this repository.

## Project Context

This repository houses the BTech research project investigating **Dynamic Partial-Order Reduction (DPOR) for concurrent multi-agent LLM workflows** — specifically studying which agent-visible tool responses make execution order matter and when DPOR preserves concurrency bug detection while reducing explored schedules.

## Before coding

1. Start with the requested milestone and its **Review output**. The technical plan defines the execution model, research questions (RQ1–RQ4), baselines and correctness obligations. Check the research log for decisions and open questions. [M01–M21 milestones](docs/milestones.md) · [Technical plan](docs/plan.md) · [Research log](docs/research-log.md)
2. M01–M05 cover design. Once M05 settles the pilot’s event boundaries, caller policy and safety property, begin M06 with a Python 3 exhaustive enumerator. Give it successor and property checks independent of the DPOR explorer. The unchecked routing fixture predicts three legal orders, with one stale publication in the read → drain → publish order. [M05 pilot model](docs/milestones.md#m05-freeze-the-pilot-model) · [M06 exhaustive reference](docs/milestones.md#m06-establish-the-exhaustive-reference) · [Routing fixture](docs/plan.md#a-routing-update-can-outlive-its-evidence)
3. Use the five-iteration roadmap for the runnable college-fest teaching example. The reproducibility guide distinguishes verified commands, planned steps and `TBD` values. Use hand-derived predictions as test expectations and report measurements from recorded runs. [Teaching example](docs/first-paper-roadmap.md#1-build-one-experiment-whose-answer-you-know) · [Reproduction commands](recreating_result_plan.md#4-execution-commands)
4. Consult the ideation document when evaluating candidate experiments and the writing guide for attribution. Record consequential design choices, external-case screening outcomes and substantive AI assistance in the research log. [Research ideation](docs/research-ideation.md) · [Writing guide](docs/research-writing-guide.md#what-to-keep-before-the-manuscript)

## Repository Structure

The [README](README.md#repository-layout) lists the project files and their roles. Keep `docs/plan.md` and `docs/first-paper-roadmap.md` in the same directory so their relative links resolve.

## Writing the Paper

Before you plan, write, revise or review any part of a paper (outline, abstract, sections, related work, citations, tables, figures, captions), read and follow the [paper-orchestra skill](.claude/skills/paper-orchestra/SKILL.md). It opens the pages with details when a step needs them.

- **Claude Code** finds it by itself, and `/paper-orchestra` starts it. **Every other agent** (Codex, ChatGPT and so on) opens the file above.
- It is not needed for code, experiments, protocols or project documents.
- If it disagrees with this file, a frozen protocol or the user, the skill loses. It gives no permission to change a paper that is on hold.

## Engineering & Research Guardrails

When adding code, fixtures, experiments, or documentation to this repo, follow the design constraints established in `docs/plan.md`:

1. **Exhaustive ground truth first:** For small finite workflows, validate against a separately written exhaustive enumerator so scheduler bugs cannot mask missing witnesses.
2. **Sound independence rules:** Only admit an adjacent swap rule between actions from different agents when both orders preserve enabledness, modeled business/agent/transport state, per-recipient observations, future choices, and safety monitor state over the declared domain. Keep unknown or uninstrumented effects conservatively ordered.
3. **Matched baselines:** When comparing exhaustive search, static/read-write DPOR, observer-aware DPOR, proposed rules, and ranking heuristics (including Jev), match fixtures, tool versions, response banks, legal schedules, depth bounds, and models.
4. **Replay fidelity:** Snapshot full execution inputs (business state, ordered inboxes, tool schemas/versions, policy/model settings, logical clock, and RNG state). Verify restored uninterrupted runs against originals before comparing branch forks.
5. **Clear evidence separation:** Explicitly separate scripted/fixed-call replay, bounded observation-dependent policies, and live LLM continuations; label native, adapted, and synthetic workflows separately; never leak post-fork labels, bug IDs, or future responses into ranker inputs.
6. **Clean commits & safety:** Never commit API keys, tokens, credentials, or large unpinned binary artifacts. Run relevant local checks/tests before committing.
