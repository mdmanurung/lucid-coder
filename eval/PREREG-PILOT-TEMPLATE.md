# Pilot preregistration (template)

Status: blank. Fill each `[ ]` only with a value the user has approved; leave it blank otherwise.
The pilot is exploratory. It sets no thresholds and decides no admission; thresholds come after the pilot, before any confirmation run.

## Known facts (2026-12-05)

- Harness: `eval/run.sh`, arms A to D as defined in `eval/README.md`.
- Existing tasks: the 25 folders in `eval/tasks/`. Six fail the grader audit (`eval/grader-audit/AUDIT.md`).
- Trigger instrumentation: `eval/triggers/triggers.js`, prompts in `eval/triggers/prompts.json`. Not yet validated on a live run.
- Schedule: `eval/schedule/schedule.js`; `eval/schedule/pilot-development.json` and `pilot-development.placeholder.tsv` hold placeholder values, not approved; its `held_out_families` is empty.
- No human readers exist, so the human study (Stage 3) is blocked.

## Intervention

- Candidate capability and version (body, description, hooks, model, host hashes): [ ]
- Baseline stack: [ ]
- Reason a skill is needed rather than a tool or a shorter instruction: [ ]

## Arms

- Arm list and what each loads: [ ]
- Short matched-instruction arm included (yes/no, text hash): [ ]
- Forced vs natural activation: [ ]

## Tasks

- Task list for the pilot: [ ]
- Family of each task: [ ]
- Audit failures from `AUDIT.md` included, fixed first, or excluded (with reason): [ ]
- Held-out families (names only; the manifest is sealed elsewhere): [ ]

## Schedule

- Seed (chosen by the user): [ ]
- Models: [ ]
- Replicates per block: [ ]
- Tools, timeout and budget per run: [ ]
- Spend cap for the whole pilot (approved by the user): [ ]

## Outcomes to record

- Primary outcome per intervention (named only; no threshold in the pilot): [ ]
- Correctness gate and critical violations: [ ]
- Trigger counts (TP, FP, FN, TN; precision and recall null when undefined): [ ]
- Cost and time (tokens, wall time, cost; missing recorded as missing, not zero): [ ]

## Handling of failures

- Timeouts, budget stops and failed runs stay in the denominator: [ ]
- Predeclared host-wide outage rule, applied to all arms: [ ]

## After the pilot

- Who sets the minimum meaningful benefit and the non-inferiority margins: [ ]
- Date the protocol hash is committed before confirmation: [ ]
