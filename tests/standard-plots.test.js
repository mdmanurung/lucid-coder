// Standard field-familiar plots registry and gap/niche proof utility.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const ROOT = path.resolve(__dirname, '..');
const SCRIPT = path.join(ROOT, 'scripts', 'standard-plots.js');
const {
  DEFAULT_REGISTRY,
  loadRegistry,
  validateRegistry,
  lookup,
  checkGap,
} = require('../scripts/standard-plots');
const { stageAgy } = require('../scripts/stage-agy');

function runCli(args, scriptPath = SCRIPT) {
  return spawnSync(process.execPath, [scriptPath, ...args], {
    cwd: ROOT,
    encoding: 'utf8',
  });
}

test('registry validates against templates/plots.{R,py} and covers all 21 pipeline skills', () => {
  const doc = loadRegistry(DEFAULT_REGISTRY);
  assert.deepEqual(validateRegistry(doc, ROOT), []);

  const r = runCli(['validate']);
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /^OK: \d+ analyses, 8 template forms, \d+ packages\./);

  // Every pipeline skill on disk (identified by vendored skillkit.py) is represented.
  const pipelineSkills = fs
    .readdirSync(path.join(ROOT, 'skills'))
    .filter(s => fs.existsSync(path.join(ROOT, 'skills', s, 'scripts', 'skillkit.py')))
    .sort();
  assert.equal(pipelineSkills.length, 21);

  const linkedSkills = new Set(doc.analyses.map(a => a.skill).filter(Boolean));
  const missing = pipelineSkills.filter(s => !linkedSkills.has(s));
  assert.deepEqual(missing, [], `pipeline skills missing from registry: ${missing.join(', ')}`);
});

test('validateRegistry rejects malformed or drifted entries', () => {
  const base = loadRegistry(DEFAULT_REGISTRY);
  const clone = () => JSON.parse(JSON.stringify(base));

  const badVersion = clone();
  badVersion.version = 2;
  assert.ok(validateRegistry(badVersion, ROOT).some(p => /version must be 1/.test(p)));

  const badTier = clone();
  badTier.precedence = badTier.precedence.filter(p => p.tier !== 'package');
  assert.ok(validateRegistry(badTier, ROOT).some(p => /missing tier "package"/.test(p)));

  const badTemplate = clone();
  badTemplate.analyses[0].plots.find(p => p.source === 'template').template = 'plot_nonexistent';
  assert.ok(validateRegistry(badTemplate, ROOT).some(p => /unknown template/.test(p)));

  const badSkill = clone();
  badSkill.analyses[0].skill = 'no-such-skill';
  assert.ok(validateRegistry(badSkill, ROOT).some(p => /does not exist/.test(p)));

  const badRole = clone();
  badRole.analyses[0].plots[0].role = 'exploratory';
  assert.ok(validateRegistry(badRole, ROOT).some(p => /invalid role/.test(p)));

  const dupAlias = clone();
  dupAlias.analyses[1].aliases.push(dupAlias.analyses[0].aliases[0]);
  assert.ok(validateRegistry(dupAlias, ROOT).some(p => /collides with analysis/.test(p)));
});

test('list outputs precedence, template forms, analyses and packages', () => {
  const txt = runCli(['list']);
  assert.equal(txt.status, 0, txt.stderr);
  assert.match(txt.stdout, /1\. \[template\]/);
  assert.match(txt.stdout, /bulk-rnaseq-de/);
  assert.match(txt.stdout, /pseudobulk-de/);

  const js = runCli(['list', '--json']);
  assert.equal(js.status, 0, js.stderr);
  const data = JSON.parse(js.stdout);
  assert.equal(data.template_forms.length, 8);
  assert.ok(data.analyses.length >= 23);
  assert.ok(data.packages.includes('DESeq2'));
  assert.ok(data.packages.includes('scanpy'));
});

test('lookup resolves by analysis id, alias, package, intersection and language filter', () => {
  const doc = loadRegistry(DEFAULT_REGISTRY);

  const byId = lookup(doc, { query: 'bulk-rnaseq-de' });
  assert.equal(byId.matched_by, 'analysis');
  assert.deepEqual(
    byId.matches.map(a => a.id),
    ['bulk-rnaseq-de'],
  );

  const byAlias = lookup(doc, { query: 'rnaseq_de' });
  assert.equal(byAlias.matched_by, 'analysis');
  assert.deepEqual(
    byAlias.matches.map(a => a.id),
    ['bulk-rnaseq-de'],
  );

  const byPkg = lookup(doc, { query: 'deseq2' });
  assert.equal(byPkg.matched_by, 'package');
  assert.deepEqual(
    byPkg.matches.map(a => a.id),
    ['bulk-rnaseq-de', 'pseudobulk-de'],
  );

  const both = lookup(doc, { analysis: 'pseudobulk-de', packageName: 'dreamlet' });
  assert.equal(both.matched_by, 'analysis+package');
  assert.deepEqual(
    both.matches.map(a => a.id),
    ['pseudobulk-de'],
  );

  const rOnly = runCli(['lookup', 'DESeq2', '--lang', 'r']);
  assert.equal(rOnly.status, 0, rOnly.stderr);
  assert.match(rOnly.stdout, /DESeq2::plotDispEsts/);
  assert.match(rOnly.stdout, /templates\/plots\.R::plot_volcano/);
  assert.doesNotMatch(rOnly.stdout, /^\s+Python:/m);

  const pyOnly = runCli(['lookup', 'scanpy', '--lang', 'python']);
  assert.equal(pyOnly.status, 0, pyOnly.stderr);
  assert.match(pyOnly.stdout, /sc\.pl\.violin/);
  assert.doesNotMatch(pyOnly.stdout, /^\s+R:/m);

  const miss = runCli(['lookup', 'completely-unknown-tool-xyz']);
  assert.equal(miss.status, 1);
  assert.match(miss.stderr, /No standard-plot entry matched/);
});

test('check-gap blocks uninspected standards, template collisions and thin wrappers', () => {
  // Missing --analysis and --package for --kind plot is a usage error (exit 1).
  const noTarget = runCli([
    'check-gap',
    '--kind',
    'plot',
    '--name',
    'custom_panel',
    '--checked',
    'plot_volcano',
    '--gap',
    'Needs custom coordinate projection not available in standard helpers',
  ]);
  assert.equal(noTarget.status, 1);
  assert.match(noTarget.stderr, /requires --analysis/);

  // Placeholder --checked and short --gap fail with exit 2.
  const placeholder = runCli([
    'check-gap',
    '--kind',
    'plot',
    '--name',
    'custom_panel',
    '--analysis',
    'bulk-rnaseq-de',
    '--checked',
    'none',
    '--gap',
    'needed',
    '--json',
  ]);
  assert.equal(placeholder.status, 2);
  const phJson = JSON.parse(placeholder.stdout);
  assert.equal(phJson.passed, false);
  assert.equal(phJson.verdict, 'GAP NOT PROVED');
  assert.ok(phJson.failures.some(f => f.startsWith('checked_existing:')));
  assert.ok(phJson.failures.some(f => f.startsWith('concrete_gap:')));

  // Inventing a volcano plot without checking plot_volcano fails with template collision.
  const dupVolcano = runCli([
    'check-gap',
    '--kind',
    'plot',
    '--name',
    'my_volcano',
    '--analysis',
    'bulk-rnaseq-de',
    '--checked',
    'ggplot2::geom_point',
    '--gap',
    'Plots log2 fold change versus adjusted p-values with dashed thresholds',
    '--json',
  ]);
  assert.equal(dupVolcano.status, 2);
  const dvJson = JSON.parse(dupVolcano.stdout);
  assert.ok(dvJson.failures.some(f => /overlaps house template plot_volcano/.test(f)));
  assert.ok(dvJson.failures.some(f => /none of the standard plots for bulk-rnaseq-de/.test(f)));

  // Plot-like --kind function also triggers template collision even if caller uses --kind function.
  const plotFnCollision = runCli([
    'check-gap',
    '--kind',
    'function',
    '--name',
    'drawCustomHeatmap',
    '--analysis',
    'bulk-rnaseq-de',
    '--checked',
    'pheatmap::pheatmap',
    '--gap',
    'Draws a gene expression matrix across biological replicates with condition bar',
    '--calls',
    '4',
    '--json',
  ]);
  assert.equal(plotFnCollision.status, 2);
  const pfJson = JSON.parse(plotFnCollision.stdout);
  assert.ok(pfJson.failures.some(f => /overlaps house template plot_heatmap/.test(f)));

  // Thin wrapper / cosmetic-only rationales fail.
  for (const weakGap of [
    'Convenience wrapper around DESeq2::plotMA to pass default alpha and ylim',
    'to change custom colours and theme on DESeq2::plotDispEsts',
    'Looks nicer than the standard plot with custom palette and labels',
  ]) {
    const res = checkGap(loadRegistry(DEFAULT_REGISTRY), {
      kind: 'function',
      name: 'helper_disp',
      analysis: 'bulk-rnaseq-de',
      packageName: 'DESeq2',
      checked: 'DESeq2::plotDispEsts,DESeq2::plotMA',
      gap: weakGap,
      calls: 4,
    });
    assert.equal(res.passed, false, weakGap);
    assert.ok(
      res.failures.some(f => f.startsWith('not_thin_wrapper:')),
      `expected not_thin_wrapper for: ${weakGap}`,
    );
  }
});

test('check-gap enforces the 3-call / 2-script rule and passes genuine gaps', () => {
  const doc = loadRegistry(DEFAULT_REGISTRY);

  // Genuine plot gap at 1 call passes as INLINE ONLY; substring "dot" inside "endothelial" does not false-collide.
  const inlinePlot = runCli([
    'check-gap',
    '--kind',
    'plot',
    '--name',
    'endothelial_niche_ring',
    '--analysis',
    'bulk-rnaseq-de',
    '--package',
    'DESeq2',
    '--checked',
    'DESeq2::plotMA,DESeq2::plotCounts,plot_volcano,plot_box',
    '--gap',
    'Plots phased allele read depth along exon coordinates per donor, which no DE summary or template supports',
    '--calls',
    '1',
    '--json',
  ]);
  assert.equal(inlinePlot.status, 0, inlinePlot.stdout + inlinePlot.stderr);
  const ipJson = JSON.parse(inlinePlot.stdout);
  assert.equal(ipJson.passed, true);
  assert.equal(ipJson.verdict, 'GAP PROVED — INLINE ONLY');
  assert.ok(ipJson.notes.some(n => /Keep custom plot code inline/.test(n)));

  // Named function below 3 calls and 2 scripts in analysis context is refused.
  const underBar = checkGap(doc, {
    kind: 'function',
    name: 'select_phased_features',
    analysis: 'bulk-rnaseq-de',
    checked: 'DESeq2::results,edgeR::filterByExpr',
    gap: 'Computes phased haplotype imbalance across heterozygous SNPs per donor, unsupported by DESeq2 or edgeR',
    calls: 2,
    scripts: 1,
    context: 'analysis',
  });
  assert.equal(underBar.passed, false);
  assert.ok(underBar.failures.some(f => f.startsWith('reuse_bar:')));

  // Same non-plot function at 3 calls passes (and "features" in name does not false-collide with plot_feature).
  const threeCalls = checkGap(doc, {
    kind: 'function',
    name: 'select_phased_features',
    analysis: 'bulk-rnaseq-de',
    checked: 'DESeq2::results,edgeR::filterByExpr',
    gap: 'Computes phased haplotype imbalance across heterozygous SNPs per donor, unsupported by DESeq2 or edgeR',
    calls: 3,
    context: 'analysis',
  });
  assert.equal(threeCalls.passed, true, threeCalls.failures.join('; '));
  assert.equal(threeCalls.verdict, 'GAP PROVED — HELPER ALLOWED');

  // Shared across 2 scripts passes even with 1 call each.
  const twoScripts = checkGap(doc, {
    kind: 'function',
    name: 'select_phased_features',
    checked: 'DESeq2::results,edgeR::filterByExpr',
    gap: 'Computes phased haplotype imbalance across heterozygous SNPs per donor, unsupported by DESeq2 or edgeR',
    calls: 1,
    scripts: 2,
    context: 'analysis',
  });
  assert.equal(twoScripts.passed, true, twoScripts.failures.join('; '));
  assert.equal(twoScripts.verdict, 'GAP PROVED — HELPER ALLOWED');

  // Package context allows < 3 calls with Abstraction Decision Test reminder.
  const pkgCtx = checkGap(doc, {
    kind: 'function',
    name: 'compute_haplotype_prior',
    checked: 'DESeq2::estimateDispersions',
    gap: 'Implements an empirical-Bayes beta-binomial prior for phased counts not offered by DESeq2',
    calls: 1,
    context: 'package',
  });
  assert.equal(pkgCtx.passed, true, pkgCtx.failures.join('; '));
  assert.match(pkgCtx.verdict, /PACKAGE CONTEXT/);

  // Explicit --analysis none works for domains outside the registry.
  const outside = runCli([
    'check-gap',
    '--kind',
    'plot',
    '--name',
    'chromatin_loop_arc',
    '--analysis',
    'none',
    '--checked',
    'plot_heatmap,plot_scatter_fit,plotgardener::plotPairsArches',
    '--gap',
    'Overlays Hi-C loop arcs with donor ATAC signal tracks across a 2 Mb locus, outside the 8 template forms',
  ]);
  assert.equal(outside.status, 0, outside.stdout + outside.stderr);
  assert.match(outside.stdout, /GAP PROVED — INLINE ONLY/);
});

test('staged Antigravity bundle ships standard-plots.js and its YAML registry', () => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'lucid-stdplots-agy-'));
  const staged = stageAgy(path.join(base, 'lucid-coder'));
  const stagedScript = path.join(staged, 'scripts', 'standard-plots.js');
  const stagedYaml = path.join(
    staged,
    'skills',
    'figure-style',
    'references',
    'standard-plots.yaml',
  );
  assert.ok(fs.existsSync(stagedScript), 'scripts/standard-plots.js staged');
  assert.ok(fs.existsSync(stagedYaml), 'standard-plots.yaml staged');

  const val = runCli(['validate'], stagedScript);
  assert.equal(val.status, 0, val.stderr);
  const lk = runCli(['lookup', 'pseudobulk-de', '--json'], stagedScript);
  assert.equal(lk.status, 0, lk.stderr);
  assert.equal(JSON.parse(lk.stdout).matches[0].id, 'pseudobulk-de');
});
