# Maintainer guide

## Project map

- `rules/`: the text the session hook injects. The files are capped and user-owned.
- `skills/lucid-coder/`: the persona skill; `skills/lucid-coder/references/house-style.md` holds every topic key.
- `skills/<name>/`: the 21 pipeline skills, each a tested script with its own suite. The contract is `docs/pipeline-skills.md`.
- `skills/review/`, `skills/rewrite/`, `skills/learn/`, `skills/rules/`, `skills/align/`, `skills/figure-style/`: the command skills.
- `hooks/`: Claude Code (`SessionStart`, `SubagentStart`, `UserPromptSubmit`) and Antigravity (`hooks/agy.js`) hooks; `hooks/lib.js` renders the rules.
- `scripts/rules.js` (learned rules), `scripts/contract.js` (analysis contracts), and `scripts/stage-agy.js` (Antigravity bundle stager).
- `templates/`: configs, figure helpers and `skillkit.py`, vendored byte-identical into each skill.
- `eval/`: the evaluation harness. `site/`: the Quarto docs site. `bench/`: benchmark projects as run; `docs/clawbio-determinism/BENCH.md` records their results.

## Commands

```bash
npm ci                                     # install Prettier devDependency
npm run format:check                       # Prettier check on JS, JSON and workflow YAML
npm test                                   # hooks, rules, templates, eval harness, consistency
pixi run -e dev test                       # npm test, then every skill suite
PYTHONDONTWRITEBYTECODE=1 pixi run -e dev \
  python -m pytest -q -p no:cacheprovider skills/<name>/tests   # one skill
quarto preview site                        # docs site
```

## Read first

- `HANDOFF.md`, sections "Check first" and "Locked decisions". A locked decision changes only when the user says so.
- The rule files are capped. The `rule files fit their budgets` test in `tests/hooks.test.js` holds the caps, and `LEARNED_BUDGET` in `hooks/lib.js` holds the learned-rule budget. Cite them; never retype the numbers. A new rule in a capped file needs a cut that the user picks.

## Commits and tests

- Add files by name, never `git add -A`: untracked working notes and `data/` sit in the checkout.
- Branch before risky work. Run `git status` and `git diff` before any reset or checkout.
- A test changes only for a changed requirement or a test error, and the commit says which. Never loosen a test to make it pass.
- Before a bug fix, add a test that fails and names the bug. After writing any test, break the code on purpose and watch it fail.
- Review a new or changed test with "Reviewing a test" in `docs/pipeline-skills.md`.
- Before saying "tests pass", quote the pass, fail and skip counts and name the suites you did not rerun.
- After two failed fixes of the same kind, stop and change approach.
- At session end, refresh the date and commit SHA in the `HANDOFF.md` header.

## Agent skills

### Issue tracker

Issues live in GitHub Issues on `mdmanurung/lucid-coder`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context. The repo has no glossary or ADR folder yet; `docs/agents/domain.md` says where they go once created.
