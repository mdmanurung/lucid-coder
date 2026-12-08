# Confirmation set: sealing

The sealed confirmation manifest must live outside every implementer worktree and outside this repository.
An agent that writes skills, rules, hooks or gates must never be able to read it.
This repository holds only development and pilot manifests; `eval/schedule/schedule.js` refuses `set: "confirmation"`.

## Split

Development and confirmation are split by task family: a mechanism, dataset or repository, never only a seed.
A family is in exactly one set. Twins and variants of a task (for example `01`, `01py`, `01sk`) share a family, so they stay together.
A development spec lists held-out family names in `held_out_families`; the generator refuses any task in those families.
The split is only as good as that list: an empty `held_out_families` holds nothing out, and `schedule.js` warns about it. The committed draft `eval/schedule/pilot-development.json` has an empty list, so it guards nothing yet.

## Who holds it

An independent evaluator, not an implementer, builds the confirmation manifest, its tasks, inputs, truth and graders.
That person stores them in a location no implementer worktree or agent session can read, and records the sha256 of each file.
The protocol hash is committed before any held-out run, as `evaluation/PREREGISTRATION.md` in the v3 bundle requires.
The schedule for the confirmation set is generated there, with a seed the user chooses at that time.

## Before a confirmation run

1. The user approves the preregistered outcomes, margins and budget (`eval/PREREG-PILOT-TEMPLATE.md` covers the pilot only).
2. The evaluator checks that no confirmation family appears in any development manifest.
3. Graders pass the audit in `eval/grader-audit/` and are frozen with their hashes.
4. Nothing from the confirmation set is used to tune prompts, descriptions, rules or gates.

## Status (2026-12-05)

No confirmation set exists. None was generated in this worktree.
