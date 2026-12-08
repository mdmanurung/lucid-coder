# Context profiles for craft and architecture review

Read this file in `craft` or `architecture` mode, before rating C1 to C5.
A context changes what counts as friction. It never relaxes a house rule or
a scientific check.

## Pick the context per file

Classify each file or task, not the repository. A package can hold an
exploratory script, and an analysis repo can hold a reusable helper module.
When files in scope differ, say so and rate each against its own context.

Use the first match:

1. The user named the context. Their choice wins within the files they named.
2. A workflow file drives it (`Snakefile`, `*.smk`, `main.nf`, a `rule` or
   `process` block): **pipeline**.
3. It sits in an installable unit (`DESCRIPTION` with `R/`, `pyproject.toml`
   with a package directory, `src/<pkg>/`) and other code imports it:
   **package**.
4. Anything else, including numbered scripts and notebooks: **analysis**.

Detection is a suggestion. Print the context you used on the first line of
the report, so the user can correct it.

## Analysis

The house style was written for this context and applies in full.

- Friction looks like: a result-changing value buried mid-script, one long
  chain that hides a denominator, a wrapper that hides the model formula, a
  pasted block per level, a figure drawn in a script.
- Expect: knobs at the top with a reason, short stages in run order, named
  intermediates a reader can inspect, biological names, sparse matrices kept
  sparse.
- The three-call rule holds. A repeated expression is not a function by
  default. A clearer abstraction below the bar goes to the user as a
  proposed rule, never as a silent exception.
- Validation: the check budget from the house rules, plus a known answer or
  an invariant when the plan asks for one.

## Pipeline

- Friction looks like: a stage that reads the newest file in a folder, config
  values defined in two places, a stage you cannot understand without
  tracing an unrelated one, a hand-written scheduler or retry loop.
- Expect: an explicit graph of stages, each with declared inputs and outputs,
  one owner per config value, resources stated, restart without rerunning
  finished stages. Use the workflow engine's own mechanism.
- A rule's script is analysis code and follows the analysis profile inside.
- Validation: the stage contract, then the changed stage and every stage
  downstream of it.

## Package

- Friction looks like: a generic `utils` module, a class with one method and
  no state, a flag argument that switches between two behaviours, an options
  dictionary that hides a scientific choice, a speculative extension point.
- Expect: a small public interface over deep internals, stable documented
  defaults, tests at the public seams.
- A single-use helper that hides coherent complexity (a numerical routine,
  a parser) is not a finding here. Use the abstraction decision test.
- The persona's "no tests, configs or argument parsers" line describes
  analysis scripts. When package code conflicts with a house rule, report
  the conflict as a question for the user. Do not resolve it in the review.
- Validation: the public contract, unit and integration tests, regression
  checks on changed behaviour.

## Signals that are never findings alone

Function length, nesting depth, pipe length, argument count and complexity
scores prompt a closer look. Report one only with an observable cost to a
named reader task. Never propose a split, a forced DRY or a line-count cut
for its own sake.

## Overengineering to flag in any context

- a wrapper that only renames a library call;
- duplicated configuration;
- catch-all recovery (`except Exception: return None`, `tryCatch(..., error = function(e) NULL)`);
- a defensive check beyond the check budget;
- a comment that restates the code;
- a dense operation where the sparse one works.

Keep consequential checks, scientific rationale comments, required error
behaviour and real dependencies.
