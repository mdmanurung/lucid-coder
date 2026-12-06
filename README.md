# lucid-coder

A Claude Code plugin for readable, reproducible R and Python in computational
biology. It gives Claude one house style for analysis code and figures, 21
tested pipeline skills for single-cell and statistics work, and rules learned
from your own corrections.

**Docs:** <https://mdmanurung.github.io/lucid-coder/>

## Install

In Claude Code:

```
/plugin marketplace add mdmanurung/lucid-coder
/plugin install lucid-coder@lucid-coder
```

Start a new session. The rules load at session start and into every subagent.

## What is inside

- **Persona and rules** (`rules/`, `skills/lucid-coder/`): headers, knobs at
  the top, checks where data enters, seeded steps, donors as the unit.
- **Learned rules** (`/lucid-coder:learn`, `/lucid-coder:rules`): a lasting
  correction becomes a rule after you approve it. Learned rules load in their
  own hook with a 9,000-character budget; approving a rule warns when active
  rules no longer fit.
- **Figure style** (`skills/figure-style/`, `templates/`): one look in ggplot2,
  ComplexHeatmap and plotnine with plotnine-extra.
- **Pipeline skills** (`skills/<name>/`): sc-qc, sc-normalize, sc-embed,
  sc-annotate, sc-markers, pseudobulk-de, sc-de, variance-partition,
  mashr-sharing, composition, milo-da, enrichment, signature-scoring,
  tf-activity, gene-programs, ccc, trajectory, velocity, mofa, group-tests and
  longitudinal. Each is a tested script with no analysis defaults, fixed
  errors and a fixed output tree.
- **Strict rewrite** (`/lucid-coder:rewrite`, experimental, off by default):
  runs only when you ask for it by name or ask to refactor code with outputs
  unchanged. It assesses first and may answer no-change. A candidate is
  accepted only if outputs stay byte-identical over two original runs and
  independent checks pass on both versions. It never commits.

## Commands

| Command | Effect |
|---|---|
| `/lucid-coder on`, `off`, `status` | Turn the persona on or off |
| `/lucid-coder lang r` (`python`, `both`, `auto`) | Choose the language rules |
| `/lucid-coder:review` | Review code against the house style; optional `scientific`, `craft`, `architecture` and `documentation` modes |
| `/lucid-coder:align` | Install the house configs into a repo |

## Develop

```bash
npm test                          # hooks, rules, templates, eval harness, consistency checks
quarto preview site               # docs site
```

GitHub Actions runs `npm test` and `claude plugin validate --strict .` on every push
(`.github/workflows/test.yml`). A second job, `skills`, runs every pipeline skill's
pytest suite in the pixi `dev` env. Each pipeline skill's test command is in its
`references/maintainer.md`. See
[Develop](https://mdmanurung.github.io/lucid-coder/develop.html) for the full
guide.
