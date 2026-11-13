# Plugin-eval routing cases

Eight `claude plugin eval` cases that check skill routing only: a prompt goes in, and the expected `lucid-coder:*` skill must fire. Case 08 is a negative control (no Skill call). Nothing checks output files, because the eval sandbox cannot write to the workspace (see `ROADMAP.md`, 2026-11-10). The repo's own harness in `eval/` keeps the output gates.

This suite is not in CI. Run it by hand after you change a skill description.

## Run

From the repo root:

```bash
claude plugin eval . --eval-dir eval/plugin-eval --runs 1 --ablation none --no-publish --trust-plugin --max-cost-usd 3
```

Add `--case '01-*'` to run one case. Each run costs about $0.20. Reports and `aggregate-result.json` go to `eval/plugin-eval/results/`, which is git-ignored.

## Case format

Each case is a folder with `prompt.md` (frontmatter for `max_turns`, `timeout_seconds`, `allowed_tools`, `runs`; the body is the prompt) and `graders/skill-fires.md`. The grader is `type: tool_used`, `tool: Skill`, with `input_match` set to the skill name. Under `--ablation with-without` a `tool_used: Skill` grader is only a display indicator unless it sets `arm: both`, so these graders set it.

| Case | Expected skill |
|---|---|
| 01-pseudobulk-de | `lucid-coder:pseudobulk-de` |
| 02-milo-da | `lucid-coder:milo-da` |
| 03-learn | `lucid-coder:learn` |
| 04-tf-activity | `lucid-coder:tf-activity` |
| 05-variance-partition | `lucid-coder:variance-partition` |
| 06-figure-style | `lucid-coder:figure-style` |
| 07-sc-qc | `lucid-coder:sc-qc` |
| 08-neg-no-skill | none (`max: 0`) |
