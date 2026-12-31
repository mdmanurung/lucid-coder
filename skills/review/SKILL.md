---
name: review
description: >-
  Review code against the lucid-coder house style and the user's active
  learned rules; optional craft and other modes. Reports findings with
  file:line and a fix; writes nothing. Use when the user says "review this
  against the house style", "lucid review", "craft review", "check my
  script's readability", or "does this follow our conventions".
argument-hint: "[scientific|craft|architecture|documentation ...] [path|diff]"
allowed-tools: Bash(node "${CLAUDE_PLUGIN_ROOT}/scripts/rules.js" list:*), Bash(git diff:*), Bash(git ls-files:*), Bash(git rev-parse:*)
---

# Review code against the house style

Read-only. The report is the only output.

## Modes

With no mode, run the house-style review below. A mode adds a lens.
Modes combine: `/lucid-coder:review craft architecture scripts/`.

| Mode | Asks | Read before reviewing |
|---|---|---|
| `scientific` | Is the experimental unit, filter, denominator, join, model, contrast, seed and testing family visible and right? | the approved plan, if lucid-lab has one |
| `craft` | Can the next reader understand and change this code? Rubric C1 to C5 below. | `references/contexts.md` |
| `architecture` | Do files, stages or modules split where the science splits? C2 to C4 across files, plus the abstraction test. | `references/contexts.md` |
| `documentation` | Do the header, Inputs and Outputs, README or docstrings match what the code does? Only contracts the change touches. | the docs the change touches |

Read `references/patterns.md` only when a finding matches a pattern's
"applies when" line, and read only that pattern. The patterns illustrate a
problem. They are not drop-in fixes and carry no proof of equivalence.

## What to read

1. The code. With no path argument or `diff`, review the working tree change:

   ```bash
   git diff HEAD
   git ls-files --others --exclude-standard
   ```

   Read each untracked file the second command lists. With a path, review
   that file or every R and Python file under that directory. In any mode
   but the default, also read the callers, tests and consumers of the
   changed code, so a finding rests on the whole execution path.
2. In any mode, the revision for every finding's location:

   ```bash
   git rev-parse --short HEAD
   ```

   Label uncommitted code `<sha>+worktree`.
3. The defaults and topic keys in
   `${CLAUDE_PLUGIN_ROOT}/skills/lucid-coder/references/house-style.md`.
   If CLAUDE_PLUGIN_ROOT is unset (e.g. in Antigravity), use the plugin root directory (two directories above this SKILL.md).
4. The user's active rules:

   ```bash
   node "${CLAUDE_PLUGIN_ROOT}/scripts/rules.js" list --status active --json
   ```

   An active rule replaces the default for its topic. The narrowest scope wins.

## Craft rubric

Five dimensions, each reported on its own. There is no composite score, no
letter grade and no ranking of the author.

| ID | Dimension | Evidence to collect | Trade-off to weigh |
|---|---|---|---|
| C1 | Scientific transparency | where the unit, assay, filter and denominator, formula, contrast, uncertainty, testing family and parameter source are stated | exposing every default can bury the method |
| C2 | Local comprehensibility | files and symbol jumps needed to trace one named operation | a well-named helper can cut burden despite one more jump |
| C3 | Change locality | definitions and unrelated files touched by one named scientific change | central config can hide which step uses a value |
| C4 | Abstraction economy | the deletion test: inline the abstraction, does complexity drop or just move? | repeated code is not always worse; a coherent single-use helper can help |
| C5 | Predictability | the real package API at the installed version, repository conventions, stable names, visible side effects | an unfamiliar idiom or new dependency is not better by default |

Give each dimension one status: `finding`, `no-issue`, `not-applicable` or
`not-assessed`, each with a one-line reason. `not-applicable` and
`not-assessed` are not passes. Line counts, nesting depth, pipe length and
complexity scores are prompts to look, never findings on their own.

## Abstraction decision test

Apply it only where a finding would add or remove a function, module, class
or config layer.

1. Prove the gap first (`code.prove_gap`): check existing package functions,
   `templates/plots.{R,py}`, and `../figure-style/references/standard-plots.yaml`.
   If an existing template or package function already covers the analytical or
   visual need (even if it only needs theme/palette styling), reject the new
   abstraction.
2. Name the scientific or computational concept and its real consumers.
3. Trace the same read or change task through the direct code and the
   abstraction. Count the calls and parameter definitions you follow.
4. List hidden knobs, extra navigation, coupling, memory or runtime cost, and
   changed errors or side effects. A consequential choice stays visible.
5. Recommend the least complex option that improves the task, with its
   trade-off. With no such option, the outcome is `no-change`.

## House rules the review keeps

These are the user's decisions. A review never relaxes them on its own.

- The three-call rule: a named function only at 3+ calls in a script or
  shared by 2+ scripts. In analysis code, an abstraction below that bar is a
  finding. A clearer exception is a proposed rule for the user to approve,
  never a silent override. Package code follows `references/contexts.md`.
- Standard plots and gap proof (`fig.standard_plots`, `code.prove_gap`): check
  `../figure-style/references/standard-plots.yaml` and `templates/plots.{R,py}`.
  Flag hand-built custom plots where a template form (the 8 publication forms)
  or a package-native diagnostic/domain plot exists, and flag any new helper
  function whose gap against existing package or template functions is unproved.
- The check budget: one name-alignment check, a cardinality argument on
  joins, a run dir never overwritten, at most one more. Never recommend an
  input audit, type check or expected count. In an analysis with
  `outputs/.layout`, an overwritten step folder is not a finding.
- The replicate: the donor is the default unit. When the design suggests
  another unit (animal, well, organoid line, visit), do not report a donor
  violation. Ask which unit the approved plan names: lucid-lab's plan if
  present, otherwise the user.
- Scripts compute, notebooks show. A script that draws a figure, or a
  notebook that fits a model, is a finding. In an analysis with
  `outputs/.layout`, an `NN_show` script (`03_show.R`) that draws figures is not one.

## Tests, gates and verify scripts

Run this step only when reviewing this plugin's own tests, eval gates
(`check.R`) or `verify_` scripts, as the `checks.generated` row in
`house-style.md` records. Skip it for a user's repository, including its
test files, and for analysis scripts. Report each breach
under topic key `checks.generated`, in the scientific-risk group:

- an `assert` under an `if` that can be false, or a loop of asserts with no
  non-empty assert before it;
- a test that still passes if the function returns its input unchanged;
- an expected value with no golden or independent recompute named as its
  source;
- a skip with no named cause, or a skip on a missing critical dependency;
- a stale name or a hard-coded input file left after a rename.

A file whose asserts are unconditional and sourced gives no finding. The
persona writes no tests for analysis scripts, so never ask for one there.

## Report

Group findings by topic key. Each finding has three parts: `file:line`, the
default or rule id it breaks, and a one-line fix.

Order the groups by consequence:

1. Scientific risk: `checks.*`, `data.*`, `repro.*`, `stats.*`.
2. Layout, comments and control flow: `files.*`, `comments.*`, `code.*`.
3. Style: `r.*`, `py.*`, `fig.*`.

Anything a formatter fixes (whitespace, quotes, line breaks, indentation) is
one line: "run `air format .`" or "run `ruff format .`". It is never a finding.

Report at most the 10 most consequential findings across all modes. Rank by
scientific consequence first, then reader burden. Say how many more there
are and which topics they fall under. One verified finding beats a list of
guesses.

### Mode findings

A finding from a mode states, in this order:

- the C-ID (craft and architecture) or topic key;
- `path:line-line @ <revision>`;
- the reader task and its observed burden ("to change `MIN_CELLS`, edit 2
  definitions in 2 files");
- the minimal alternative;
- the trade-off and what could regress;
- `observed` (you read it in the source) or `hypothesis` (unverified).

Before reporting a high-impact scientific finding, read the code path that
produces it, or give a minimal probe the user can run. Otherwise label it
`hypothesis`. A predicted time saving is a hypothesis, never a measurement.

### Outcome

Every mode run ends with one outcome line.

- `findings`: at least one finding, each marked `observed` or `hypothesis`.
- `no-change`: every dimension in scope was assessed and none has a
  consequential problem. State the scope reviewed and what was not tested.
  It claims no equivalence and no scientific validity.
- `insufficient-evidence`: a dimension is `not-assessed`, every dimension is
  `not-applicable`, or a scientific question is open. Name the missing evidence.
- A known scientific defect ends the craft review. Report it as a scientific
  finding for the user, or for a lucid-lab plan if one is active. Never
  frame a scientific fix as a craft change.

A `no-change` or `insufficient-evidence` outcome is not a verified rewrite.
Only a rewrite that passed its checks is verified, and this skill never
makes one.

### Regression line

If the change is a refactor, meaning behaviour is meant to be unchanged, ask
whether outputs were compared before and after. If a `results/<run_dir>/`
exists, name the command:

```bash
diff -r results/<previous_run> results/<new_run>
```

### Repo-wide patterns

A pattern across many files (`=` assignment, 4-space indent, inline palettes
in N files) is one proposed-rule suggestion, not N findings. Give the exact
command for the user to run or decline, with the file count in `--why`. Wrap
values in single quotes; write a single quote inside a value as `'\''`.
`%>%` is the exception: the house style is `|>` always, so report it as one
`r.pipe` finding with the file count and never propose a rule that keeps it.
Example for `=` assignment in 40 files:

```bash
node "${CLAUDE_PLUGIN_ROOT}/scripts/rules.js" propose --topic 'r.assign' --scope repo \
  --statement 'Keep = for assignment in this repository.' \
  --why 'repo-review: = assignment in 40 files; switching to <- would touch all of them' \
  --source repo-review
```

### lucid-lab

scilintr is a separate install; lucid-lab's `analyze` and
`verify` run it when it is present. If it is installed (`scilintr` on `PATH`
for Python, the R package `scilintr` for R), do not
repeat its findings (bare `except`, `setwd()`, unseeded randomness, global
warning suppression). Write one line instead: "scilintr covers X; run
`scilintr` or `/lucid-lab:verify`." Do not repeat a lucid-lab plan
review either: cite the plan and review only the code.

## After the report

A finding never authorizes an edit. A rewrite needs the user to ask for one
explicitly. Then hand off to `lucid-coder:rewrite`, which runs its own checks.
That skill may be absent from this version; if so, say so and stop.

## Never

- Never edit a file.
- Never run `propose`, `approve` or `trust`. Show the command and stop.
- Never claim numerical equivalence from a diff you did not run.
- Never report a finding without a `file:line`.
- Never give a composite score, a letter grade or a verdict on the author.
