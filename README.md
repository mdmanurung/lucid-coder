# lucid-coder

A Claude Code and Antigravity plugin for house-styled, reproducible R and Python
in computational biology. It gives the agent one house style for analysis code
and figures, 21 tested pipeline skills for single-cell and statistics work, and
rules learned from your own corrections.

**Docs:** <https://mdmanurung.github.io/lucid-coder/>

## Install

In Claude Code:

```
/plugin marketplace add mdmanurung/lucid-coder
/plugin install lucid-coder@lucid-coder
```

Start a new session. The rules load at session start and into every subagent.

In Antigravity, from a release `.zip`:

```bash
agy plugin install https://github.com/mdmanurung/lucid-coder/releases/latest/download/lucid-coder-agy.zip
```

Or from a clone of this repository:

```bash
node scripts/stage-agy.js /tmp/lucid-agy/lucid-coder
agy plugin install /tmp/lucid-agy/lucid-coder
```

## What is inside

- **Persona and rules** (`rules/`, `skills/lucid-coder/`): headers, knobs at
  the top, checks where data enters, seeded steps, donors as the unit.
- **Learned rules** (`/lucid-coder:learn`, `/lucid-coder:rules`): a lasting
  correction becomes a rule after you approve it. Learned rules load in their
  own hook with a 9,000-character budget; approving a rule warns when active
  rules no longer fit.
- **Figure style** (`skills/figure-style/`, `templates/`, `scripts/standard-plots.js`):
  one look in ggplot2, ComplexHeatmap and plotnine with plotnine-extra, plus a
  standard-plots registry and gap-proof utility (`node scripts/standard-plots.js
  lookup` / `check-gap`) that defaults to `templates/plots.*` and package-native
  diagnostic plots before allowing custom plots or new functions.
- **Pipeline skills** (`skills/<name>/`): sc-qc, sc-normalize, sc-embed,
  sc-annotate, sc-markers, pseudobulk-de, sc-de, variance-partition,
  mashr-sharing, composition, milo-da, enrichment, signature-scoring,
  tf-activity, gene-programs, ccc, trajectory, velocity, mofa, group-tests and
  longitudinal. Each is a tested script with no analysis defaults (package
  defaults kept fixed are listed per skill under "Fixed method settings"),
  fixed errors and a fixed output tree.
- **Strict rewrite** (`/lucid-coder:rewrite`, experimental, off by default):
  runs only when you ask for it by name or ask to refactor code with outputs
  unchanged. It assesses first and may answer no-change. A candidate is
  accepted only if outputs stay byte-identical over two original runs and
  independent checks pass on both versions. It never commits.

## Commands

| Command | Effect |
|---|---|
| `/lucid-coder status` | Show persona mode, language tier, review profile and nudge state |
| `/lucid-coder off`, `/lucid-coder on` | Turn the persona off or on |
| `/lucid-coder lang r` (`python`, `both`, `auto`) | Choose which language rules load |
| `/lucid-coder profile standard` (`off`, `lightweight`, `rigorous`) | Choose the review profile for this repo; review stays manual |
| `/lucid-coder nudge off` | Stop the one-line "save this as a rule?" offer |
| `/lucid-coder:learn` | Save a correction as a rule |
| `/lucid-coder:rules` | List, approve, retire, import or trust rules |
| `/lucid-coder:review` | Review code against the house style, with optional scientific, craft, architecture and documentation modes; writes nothing |
| `/lucid-coder:rewrite` | Experimental: refactor with outputs unchanged; runs only when you ask for it |
| `/lucid-coder:align` | Install the house configs (air, ruff, lintr, palettes) into a repo, one diff at a time |

`on`, `off`, `lang` and `profile` take effect at the next session start or
`/clear`.

## Run the pipeline skills

Claude runs a skill's script for you. The scripts need the pinned pixi
environment in `pixi.toml`, and node for `scripts/contract.js`. From a clone
of this repository:

```bash
pixi install -e dev
pixi run -e dev setup-r      # osx-arm64 only: builds dreamlet from source
pixi run -e dev python skills/pseudobulk-de/scripts/pseudobulk_de.py --demo --outdir demo_out
```

R engines find `Rscript` from `RSCRIPT`, else `PATH`. A skill never installs
a package.

### Headless sessions

In `claude -p`, a tool call that needs permission is denied, so a skill run
stops after its questions. Allow the commands a skill run uses in the
project's `.claude/settings.json`:

```json
{
  "permissions": {
    "allow": [
      "Bash(pixi run:*)",
      "Bash(python:*)",
      "Bash(node:*)",
      "Bash(Rscript:*)",
      "Bash(sha256sum:*)"
    ]
  }
}
```

Or pass the same rules on the command line:
`claude -p --allowedTools "Bash(pixi run:*)" "Bash(node:*)" ...`. On a SLURM
cluster, add `"Bash(srun:*)"`. These prefixes let Claude run any `python` or
`node` command, so narrow them to your own paths if you need to.

## Review profiles

A profile is opt-in and set per repo. It takes effect at the next session
start or `/clear`, like `lang`. The default, `off`, keeps the injected text
unchanged.

| Profile | What Claude does |
|---|---|
| `lightweight` | Self-checks its own change; reviews only when asked |
| `standard` | Offers one structured review after a substantive change |
| `rigorous` | Offers one independent read-only review after a consequential change |

Review runs only when you invoke `/lucid-coder:review`. No hook triggers it at
the end of a task: that waits for a live trace that proves such a hook works.
A profile can turn discretionary review on or off. It never switches a
mandatory gate or check. `hooks/fingerprint.js` holds a helper for one review
per fingerprint (the mode plus the source, plan, check and context hashes); no
hook uses it yet.

Subagents get the authoring persona. To keep it out of a read-only reviewer,
set `LUCID_SUBAGENT_MATCHER` before you start Claude Code. Only agent types
that match the regex get the persona; an empty `agent_type` still gets it.
The match is on the agent's name only, so list your own reviewer names.

```bash
# skip agent types with a word starting "review" or "audit" (code-review, security-auditor)
export LUCID_SUBAGENT_MATCHER='^(?!.*(?<![a-z])(review|audit))'
```

This example still gives the persona to `preview-builder`, and also to a
reviewer named `code-critic`; add such names to the pattern yourself.
`LUCID_SUBAGENT_MATCHER` applies in Claude Code only (Antigravity `SessionStart`
payloads do not carry an `agent_type` field).

## Troubleshooting

| You see | Do |
|---|---|
| `Warning: N active rules exceed the injection budget and will not reach the model.` | Retire or narrow rules: `/lucid-coder:rules`, then `list --status active` |
| `lucid-coder.rules.json in this repo is not trusted; run /lucid-coder:rules trust after reviewing it.` | Read the file, then trust it with `/lucid-coder:rules`; any edit needs trust again |
| `ERROR: outdir already exists: <dir>; pick a new one` | Give the skill a new `--outdir`; a run never overwrites one |
| `ERROR: Rscript not found; set RSCRIPT or put Rscript on PATH` | Run inside the pixi env, or set `RSCRIPT` |
| `ERROR: unexpected <type>: <message>; traceback in <log>` | An input the skill does not guard yet; open the log and file an issue with it |
| The persona does not load | Run `/lucid-coder status`; after `on` or `lang`, start a new session or `/clear` |

## Limits

- The skill tests run synthetic demos and check the command-line contract.
  They do not validate results on your data.
- Repeat runs on one host and thread count match; results can differ across CPU
  architectures, BLAS builds or thread counts.
- The plugin picks no analysis value for you. Each skill lists the package
  defaults it keeps under "Fixed method settings".
- Review reports and never edits. Rewrite runs only when you ask for it, by
  name or as a refactor with outputs unchanged, and it never commits.

## Develop

```bash
npm ci                            # install Prettier devDependency
npm run format:check              # Prettier check on JS, JSON and workflow YAML
npm test                          # hooks, rules, templates, eval harness, consistency checks
pixi run -e dev test              # npm test, then every pipeline skill suite
quarto preview site               # docs site
```

GitHub Actions runs `npm ci`, `npm run format:check`, `npm test`, and
`claude plugin validate --strict .` on every push (`.github/workflows/test.yml`).
Locally, run `claude plugin validate --strict .` in
a clean checkout without `.pixi/` (a populated `.pixi/` tree exceeds its file-scan
timeout). For Antigravity, stage and validate with
`npm run stage:agy -- /tmp/lucid-agy/lucid-coder && agy plugin validate --strict /tmp/lucid-agy/lucid-coder`.
A second job, `skills`, runs every pipeline skill's
pytest suite in the pixi `dev` env. Each pipeline skill's test command is in its
`references/maintainer.md`. Maintainer rules are in `AGENTS.md`. See
[Develop](https://mdmanurung.github.io/lucid-coder/develop.html) for the full
guide.

## License and citation

`lucid-coder` is released under the MIT License (`LICENSE`), except
`eval/tasks/07_repeated-visits/`, `eval/tasks/07b_repeated-visits-na/`, and
`eval/tasks/07c_repeated-visits-implicit/`, which redistribute subsetted MOCHA
benchmark tables under GPL-3.0 (`NOTICE.md` and `LICENSE-GPL-3.0.txt` in each
task directory; excluded from installed plugin bundles).

If you use `lucid-coder` in your work, please cite `CITATION.cff`.
