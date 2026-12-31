#!/usr/bin/env node
// Standard field-familiar plot registry lookup and gap/niche proof gate.
// Precedence: templates/plots.{R,py} first for the 8 house publication forms,
// package-native functions for diagnostics and domain-specific plots, custom
// plot code or new functions only after proving a gap.
// Exit 0 ok / gap proved, 1 usage or not found, 2 gap not proved or invalid registry.
const fs = require('fs');
const path = require('path');
const { parseArgs } = require('util');
const yaml = require('./yaml-lite');

const ROOT = path.resolve(__dirname, '..');
const DEFAULT_REGISTRY = path.join(
  ROOT,
  'skills',
  'figure-style',
  'references',
  'standard-plots.yaml',
);

const USAGE = `Usage: node scripts/standard-plots.js <command> [options]
  list [--json]
      List all registered analyses, packages, and the 8 templates/plots.* forms.
  lookup [<query>] [--analysis ID] [--package PKG] [--lang r|python|both] [--json]
      Show standard field-familiar plots for an analysis or package.
  check-gap --kind plot|function --name NAME --checked FN1,FN2 --gap REASON
            [--analysis ID|none] [--package PKG] [--calls N] [--scripts N]
            [--context analysis|pipeline|package] [--json]
      Prove a concrete gap/niche against standard templates and package functions
      before writing custom plot code or defining a new helper function.
  validate [--registry PATH]
      Validate the standard-plots YAML registry against disk (templates & skills).`;

const ROLES = new Set(['diagnostic', 'publication']);
const SOURCES = new Set(['template', 'package', 'standard']);
const CONTEXTS = new Set(['analysis', 'pipeline', 'package']);
const PLACEHOLDER_RE = /^(none|n\/a|na|nothing|tbd|todo|null|nil|-|\?+)$/i;
// Rationales that only ask for a thin wrapper or cosmetic restyling, not a capability gap.
const THIN_WRAPPER_RE =
  /^\s*(?:just\s+|a\s+|an\s+)?(?:thin\s+)?(?:wrapper|convenience(?:\s+(?:wrapper|function|helper))?|shorthand|alias|rename|restyle|recolou?r|prettier|nicer|cleaner(?:\s+(?:syntax|wrapper|api))?|custom\s+(?:colou?rs?|theme|palette|labels?|titles?)|looks?\s+(?:nicer|better|cleaner)|match(?:es|ing)?\s+(?:house\s+)?(?:style|theme))\b/i;
const ONLY_COSMETIC_RE =
  /^(?:to\s+)?(?:set|change|tweak|adjust|apply|add|use)\s+(?:default|custom|house)?\s*(?:colou?rs?|theme|fonts?|titles?|labels?|palette|arguments?|defaults?)\b[^.;]*$/i;

const norm = s =>
  String(s || '')
    .trim()
    .toLowerCase()
    .replace(/[_\s]+/g, '-');

const normPkg = s =>
  String(s || '')
    .trim()
    .toLowerCase()
    .replace(/[\s_-]+/g, '');

const normToken = s =>
  String(s || '')
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '');

function loadRegistry(registryPath = DEFAULT_REGISTRY) {
  let text;
  try {
    text = fs.readFileSync(registryPath, 'utf8');
  } catch (e) {
    throw new Error(`Cannot read registry ${registryPath}: ${e.message}`);
  }
  try {
    return yaml.parse(text);
  } catch (e) {
    throw new Error(`Cannot parse registry ${registryPath}: ${e.message}`);
  }
}

function validateRegistry(doc, rootDir = ROOT) {
  const problems = [];
  const isMap = v => v !== null && typeof v === 'object' && !Array.isArray(v);
  const str = v => typeof v === 'string' && v.trim() !== '';

  if (!isMap(doc)) return ['registry root must be a YAML map'];
  if (doc.version !== 1) problems.push('version must be 1');

  if (!Array.isArray(doc.precedence) || doc.precedence.length === 0) {
    problems.push('precedence must be a non-empty list');
  } else {
    const tiers = new Set();
    for (const p of doc.precedence) {
      if (!isMap(p) || !str(p.tier) || !str(p.rule)) {
        problems.push('each precedence item must have tier and rule');
      } else {
        tiers.add(p.tier);
      }
    }
    for (const req of ['template', 'package', 'custom']) {
      if (!tiers.has(req)) problems.push(`precedence is missing tier "${req}"`);
    }
  }

  if (!Array.isArray(doc.gap_proof_criteria) || doc.gap_proof_criteria.length === 0) {
    problems.push('gap_proof_criteria must be a non-empty list');
  } else {
    for (const c of doc.gap_proof_criteria) {
      if (!isMap(c) || !str(c.id) || !str(c.requirement)) {
        problems.push('each gap_proof_criteria item must have id and requirement');
      }
    }
  }

  const templateNames = new Set();
  const rPlotsPath = path.join(rootDir, 'templates', 'plots.R');
  const pyPlotsPath = path.join(rootDir, 'templates', 'plots.py');
  const rPlotsSrc = fs.existsSync(rPlotsPath) ? fs.readFileSync(rPlotsPath, 'utf8') : null;
  const pyPlotsSrc = fs.existsSync(pyPlotsPath) ? fs.readFileSync(pyPlotsPath, 'utf8') : null;

  if (!Array.isArray(doc.template_forms) || doc.template_forms.length === 0) {
    problems.push('template_forms must be a non-empty list');
  } else {
    for (const tf of doc.template_forms) {
      if (
        !isMap(tf) ||
        !str(tf.name) ||
        !str(tf.form) ||
        !str(tf.r) ||
        !str(tf.python) ||
        !str(tf.use_for)
      ) {
        problems.push(`template_forms entry missing required fields: ${JSON.stringify(tf)}`);
        continue;
      }
      if (templateNames.has(tf.name)) problems.push(`duplicate template_form: ${tf.name}`);
      templateNames.add(tf.name);
      if (rPlotsSrc && !new RegExp(`^${tf.name}\\s*<-\\s*function\\(`, 'm').test(rPlotsSrc)) {
        problems.push(`template_form ${tf.name} is not defined in templates/plots.R`);
      }
      if (pyPlotsSrc && !new RegExp(`^def ${tf.name}\\(`, 'm').test(pyPlotsSrc)) {
        problems.push(`template_form ${tf.name} is not defined in templates/plots.py`);
      }
    }
  }

  if (!Array.isArray(doc.analyses) || doc.analyses.length === 0) {
    problems.push('analyses must be a non-empty list');
    return problems;
  }

  const seenIds = new Set();
  const seenAliases = new Map();
  const hasSkillsDir = fs.existsSync(path.join(rootDir, 'skills'));

  for (const a of doc.analyses) {
    if (!isMap(a) || !str(a.id) || !str(a.title)) {
      problems.push(`analysis missing id or title: ${JSON.stringify(a)}`);
      continue;
    }
    const idKey = norm(a.id);
    if (seenIds.has(idKey)) problems.push(`duplicate analysis id: ${a.id}`);
    seenIds.add(idKey);

    if (a.aliases != null) {
      if (!Array.isArray(a.aliases) || !a.aliases.every(str)) {
        problems.push(`${a.id}: aliases must be a list of strings`);
      } else {
        for (const al of a.aliases) {
          const alKey = norm(al);
          if (seenAliases.has(alKey)) {
            problems.push(
              `${a.id}: alias "${al}" collides with analysis "${seenAliases.get(alKey)}"`,
            );
          } else {
            seenAliases.set(alKey, a.id);
          }
        }
      }
    }

    if (a.skill != null) {
      if (!str(a.skill)) {
        problems.push(`${a.id}: skill must be a non-empty string`);
      } else if (
        hasSkillsDir &&
        !fs.existsSync(path.join(rootDir, 'skills', a.skill, 'SKILL.md'))
      ) {
        problems.push(`${a.id}: linked skill skills/${a.skill}/SKILL.md does not exist`);
      }
    }

    if (!Array.isArray(a.packages) || a.packages.length === 0 || !a.packages.every(str)) {
      problems.push(`${a.id}: packages must be a non-empty list of strings`);
    }

    if (!Array.isArray(a.plots) || a.plots.length === 0) {
      problems.push(`${a.id}: plots must be a non-empty list`);
      continue;
    }

    const plotNames = new Set();
    for (const p of a.plots) {
      if (!isMap(p) || !str(p.name) || !str(p.r) || !str(p.python) || !str(p.why)) {
        problems.push(`${a.id}: plot missing required fields: ${JSON.stringify(p)}`);
        continue;
      }
      if (plotNames.has(p.name)) problems.push(`${a.id}: duplicate plot name ${p.name}`);
      plotNames.add(p.name);
      if (!ROLES.has(p.role)) problems.push(`${a.id}.${p.name}: invalid role "${p.role}"`);
      if (!SOURCES.has(p.source)) problems.push(`${a.id}.${p.name}: invalid source "${p.source}"`);
      if (p.source === 'template' && !str(p.template)) {
        problems.push(`${a.id}.${p.name}: source "template" requires a template field`);
      }
      if (p.template != null && !templateNames.has(p.template)) {
        problems.push(`${a.id}.${p.name}: unknown template "${p.template}"`);
      }
    }
  }

  for (const [alKey, owner] of seenAliases.entries()) {
    if (seenIds.has(alKey) && owner !== alKey) {
      problems.push(`alias "${alKey}" on "${owner}" collides with analysis id "${alKey}"`);
    }
  }

  return problems;
}

function allPackages(doc) {
  const seen = new Map();
  for (const a of doc.analyses || []) {
    for (const pkg of a.packages || []) {
      const key = normPkg(pkg);
      if (!seen.has(key)) seen.set(key, pkg);
    }
  }
  return [...seen.values()].sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase()));
}

function matchesAnalysis(a, query) {
  const q = norm(query);
  if (!q) return false;
  if (norm(a.id) === q) return 'exact';
  if (a.skill && norm(a.skill) === q) return 'exact';
  if ((a.aliases || []).some(al => norm(al) === q)) return 'exact';
  if (
    norm(a.id).includes(q) ||
    norm(a.title).includes(q) ||
    (a.aliases || []).some(al => norm(al).includes(q))
  ) {
    return 'partial';
  }
  return false;
}

function matchesPackage(a, pkgQuery) {
  const q = normPkg(pkgQuery);
  if (!q) return false;
  if ((a.packages || []).some(p => normPkg(p) === q)) return 'exact';
  if ((a.packages || []).some(p => normPkg(p).includes(q))) return 'partial';
  return false;
}

function lookup(doc, { query, analysis, packageName } = {}) {
  const analyses = doc.analyses || [];

  if (analysis || packageName) {
    let matches = analyses;
    if (analysis) {
      const exact = matches.filter(a => matchesAnalysis(a, analysis) === 'exact');
      matches = exact.length ? exact : matches.filter(a => matchesAnalysis(a, analysis));
    }
    if (packageName) {
      const exact = matches.filter(a => matchesPackage(a, packageName) === 'exact');
      matches = exact.length ? exact : matches.filter(a => matchesPackage(a, packageName));
    }
    return {
      query: { analysis: analysis || null, package: packageName || null },
      matched_by: [analysis && 'analysis', packageName && 'package'].filter(Boolean).join('+'),
      precedence: doc.precedence,
      matches,
    };
  }

  if (!query) {
    throw new Error('lookup needs a query, --analysis <id>, or --package <pkg>');
  }

  const exactAnalysis = analyses.filter(a => matchesAnalysis(a, query) === 'exact');
  if (exactAnalysis.length) {
    return { query, matched_by: 'analysis', precedence: doc.precedence, matches: exactAnalysis };
  }
  const exactPkg = analyses.filter(a => matchesPackage(a, query) === 'exact');
  if (exactPkg.length) {
    return { query, matched_by: 'package', precedence: doc.precedence, matches: exactPkg };
  }
  const partialAnalysis = analyses.filter(a => matchesAnalysis(a, query));
  const partialPkg = analyses.filter(a => matchesPackage(a, query));
  const qNorm = norm(query);
  const partialPlot = analyses.filter(a =>
    (a.plots || []).some(
      p =>
        norm(p.name).includes(qNorm) || norm(p.r).includes(qNorm) || norm(p.python).includes(qNorm),
    ),
  );
  const merged = [];
  const seen = new Set();
  for (const a of [...partialAnalysis, ...partialPkg, ...partialPlot]) {
    if (!seen.has(a.id)) {
      seen.add(a.id);
      merged.push(a);
    }
  }
  return {
    query,
    matched_by: merged.length ? 'partial' : 'none',
    precedence: doc.precedence,
    matches: merged,
  };
}

// Extract recognizable function/plot identifiers from an analysis entry so
// check-gap can verify the caller actually inspected standard options.
function extractCandidates(matches, templateForms) {
  const candidates = new Map(); // normToken -> display label
  const add = label => {
    const t = normToken(label);
    if (t.length >= 3 && !candidates.has(t)) candidates.set(t, label);
  };
  const fnRe =
    /\b(?:[A-Za-z][A-Za-z0-9_.]*::[A-Za-z0-9_.]+|[a-z]{1,6}\.pl\.[A-Za-z0-9_]+|milo\.[a-z0-9_]+|mofax\.[a-z0-9_]+|g\.[a-z0-9_]+|plot_[a-z0-9_]+|scanpy_dotplot)\b/g;

  for (const a of matches) {
    for (const p of a.plots || []) {
      add(p.name);
      if (p.template) add(p.template);
      for (const field of [p.r, p.python]) {
        for (const m of String(field || '').matchAll(fnRe)) {
          add(m[0]);
          const bare = m[0].split(/::|\./).pop();
          if (bare && bare.length >= 5) add(bare);
        }
      }
    }
  }
  const templateIndex = new Map();
  for (const tf of templateForms || []) {
    templateIndex.set(tf.name, tf);
  }
  return { candidates, templateIndex };
}

const normWords = s =>
  String(s || '')
    .replace(/([a-z0-9])([A-Z])/g, '$1-$2')
    .trim()
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter(Boolean);

const PLOT_NAME_WORDS = new Set([
  'plot',
  'plots',
  'fig',
  'figure',
  'chart',
  'graph',
  'draw',
  'viz',
  'volcano',
  'heatmap',
  'dotplot',
  'boxplot',
  'slopegraph',
  'violin',
  'umap',
  'tsne',
  'pca',
  'mds',
  'ma',
  'bcv',
  'histogram',
  'hist',
  'barplot',
  'forest',
  'scatter',
  'beeswarm',
  'embedding',
  'composition',
  'dimplot',
  'featureplot',
]);

function isPlotLikeName(name) {
  const words = normWords(name);
  return words.some(w => PLOT_NAME_WORDS.has(w));
}

// Map common plot keywords in a proposed name to the matching house template form.
const TEMPLATE_KEYWORDS = {
  plot_volcano: ['volcano'],
  plot_box: ['box', 'boxplot', 'slopegraph', 'violin', 'jitter', 'stripplot'],
  plot_heatmap: ['heatmap'],
  plot_dotplot: ['dotplot', 'dot'],
  plot_embedding: ['umap', 'tsne', 'embedding', 'dimplot', 'pca', 'mds'],
  plot_feature: ['feature', 'featureplot'],
  plot_composition: ['composition', 'stackedbar', 'stacked', 'proportions'],
  plot_scatter_fit: ['scatter', 'correlation', 'regression'],
};

function findCollidingTemplate(proposedName, templateForms) {
  const words = normWords(proposedName);
  const full = normToken(proposedName);
  for (const tf of templateForms || []) {
    if (full === normToken(tf.name)) return tf;
    const keys = TEMPLATE_KEYWORDS[tf.name] || [];
    if (keys.some(k => words.includes(k) || (k.length >= 6 && full.includes(k)))) return tf;
  }
  return null;
}

function checkedMatchesCandidate(checkedItems, candidateLabel) {
  const candTok = normToken(candidateLabel);
  const candBare = normToken(candidateLabel.split(/::|\./).pop());
  return checkedItems.some(item => {
    const itemTok = normToken(item);
    const itemBare = normToken(item.split(/::|\./).pop());
    return (
      itemTok === candTok ||
      (candBare.length >= 5 && (itemBare === candBare || itemTok === candBare)) ||
      (itemTok.length >= 5 && candTok.includes(itemTok)) ||
      (candTok.length >= 5 && itemTok.includes(candTok))
    );
  });
}

function checkGap(doc, opts) {
  const kind = opts.kind;
  const name = String(opts.name || '').trim();
  const context = opts.context || 'analysis';
  const rawChecked = String(opts.checked || '');
  const gap = String(opts.gap || '').trim();
  const analysis = opts.analysis ? String(opts.analysis).trim() : null;
  const packageName = opts.packageName ? String(opts.packageName).trim() : null;
  const calls = opts.calls != null ? Number(opts.calls) : null;
  const scripts = opts.scripts != null ? Number(opts.scripts) : null;

  if (!['plot', 'function'].includes(kind)) {
    throw new Error('--kind must be "plot" or "function"');
  }
  if (!name) throw new Error('--name is required');
  if (!CONTEXTS.has(context)) {
    throw new Error(`--context must be one of: ${[...CONTEXTS].join(', ')}`);
  }
  if (calls != null && (!Number.isInteger(calls) || calls < 1)) {
    throw new Error('--calls must be a positive integer');
  }
  if (scripts != null && (!Number.isInteger(scripts) || scripts < 1)) {
    throw new Error('--scripts must be a positive integer');
  }
  if (kind === 'plot' && !analysis && !packageName) {
    throw new Error(
      '--kind plot requires --analysis <id|none> or --package <pkg> so standard plots are checked first',
    );
  }

  const checkedItems = rawChecked
    .split(',')
    .map(s => s.trim())
    .filter(Boolean);

  const failures = [];
  const notes = [];

  if (checkedItems.length === 0 || checkedItems.every(item => PLACEHOLDER_RE.test(item))) {
    failures.push(
      'checked_existing: --checked must name the actual template or package functions inspected (not empty or "none").',
    );
  }

  if (!gap || PLACEHOLDER_RE.test(gap) || gap.length < 20) {
    failures.push(
      'concrete_gap: --gap must give a specific reason (>= 20 chars) why no existing template or package function works.',
    );
  } else if (THIN_WRAPPER_RE.test(gap) || ONLY_COSMETIC_RE.test(gap)) {
    failures.push(
      'not_thin_wrapper: --gap describes a thin wrapper or cosmetic styling tweak rather than a missing capability; style the package or template output directly.',
    );
  }

  let matchedAnalyses = [];
  if ((analysis && norm(analysis) !== 'none') || packageName) {
    const res = lookup(doc, {
      analysis: analysis && norm(analysis) !== 'none' ? analysis : null,
      packageName,
    });
    matchedAnalyses = res.matches;
    if (matchedAnalyses.length === 0) {
      notes.push(
        `No registry entry matched ${[analysis && `analysis="${analysis}"`, packageName && `package="${packageName}"`].filter(Boolean).join(', ')}; verify against the package's own documentation.`,
      );
    }
  }

  const { candidates } = extractCandidates(matchedAnalyses, doc.template_forms);
  const candidateList = [...new Set(candidates.values())];
  const checkPlotRegistry = kind === 'plot' || isPlotLikeName(name);

  if (checkPlotRegistry) {
    const collidingTemplate = findCollidingTemplate(name, doc.template_forms);
    if (collidingTemplate && !checkedMatchesCandidate(checkedItems, collidingTemplate.name)) {
      failures.push(
        `checked_existing: "${name}" overlaps house template ${collidingTemplate.name} (${collidingTemplate.r} / ${collidingTemplate.python}); inspect it and list ${collidingTemplate.name} in --checked if it genuinely cannot cover the case.`,
      );
    }

    if (matchedAnalyses.length > 0 && checkedItems.length > 0) {
      const anyMatch = candidateList.some(c => checkedMatchesCandidate(checkedItems, c));
      if (!anyMatch) {
        const standardNames = matchedAnalyses.flatMap(a =>
          a.plots.map(p => (p.template ? `${p.name} (${p.template})` : p.name)),
        );
        failures.push(
          `checked_existing: none of the standard plots for ${matchedAnalyses.map(a => a.id).join(', ')} appear in --checked. Inspect first: ${standardNames.slice(0, 8).join(', ')}.`,
        );
      }
    }
  }

  // Reuse bar: house rule code.functions (3+ calls or 2+ scripts in analysis/pipeline).
  const effCalls = calls == null ? 1 : calls;
  const effScripts = scripts == null ? 1 : scripts;
  let verdict = 'GAP PROVED';

  if (kind === 'function') {
    if (context === 'analysis' || context === 'pipeline') {
      if (calls == null && scripts == null) {
        failures.push(
          'reuse_bar: --kind function in analysis/pipeline context requires --calls <n> or --scripts <n> (house rule code.functions: 3+ calls in a script or 2+ scripts).',
        );
      } else if (effCalls < 3 && effScripts < 2) {
        failures.push(
          `reuse_bar: named function in ${context} context has calls=${effCalls}, scripts=${effScripts}; keep custom code inline until 3+ calls in a script or shared across 2+ scripts (house rule code.functions).`,
        );
      } else {
        verdict = 'GAP PROVED — HELPER ALLOWED';
      }
    } else {
      verdict =
        effCalls >= 3 || effScripts >= 2
          ? 'GAP PROVED — HELPER ALLOWED'
          : 'GAP PROVED — PACKAGE CONTEXT (apply Abstraction Decision Test)';
    }
  } else {
    // kind === 'plot'
    if (context === 'package') {
      verdict = 'GAP PROVED — CUSTOM PLOT ALLOWED (package context)';
    } else if (effCalls >= 3 || effScripts >= 2) {
      verdict = 'GAP PROVED — CUSTOM PLOT HELPER ALLOWED';
    } else {
      verdict = 'GAP PROVED — INLINE ONLY';
      notes.push(
        'Keep custom plot code inline (do not wrap in a named function until 3+ calls in a script or shared across 2+ scripts).',
      );
    }
  }

  const passed = failures.length === 0;
  return {
    passed,
    verdict: passed ? verdict : 'GAP NOT PROVED',
    kind,
    name,
    context,
    analysis: analysis || null,
    package: packageName || null,
    checked: checkedItems,
    gap,
    calls,
    scripts,
    matched_analyses: matchedAnalyses.map(a => a.id),
    failures,
    notes,
  };
}

function formatList(doc) {
  const lines = [];
  lines.push('Precedence:');
  for (const [i, p] of doc.precedence.entries()) {
    lines.push(`  ${i + 1}. [${p.tier}] ${p.rule}`);
  }
  lines.push('');
  lines.push(
    `Template forms (${doc.template_forms.length} in templates/plots.R and templates/plots.py):`,
  );
  for (const tf of doc.template_forms) {
    lines.push(`  - ${tf.name} (${tf.form}): ${tf.use_for}`);
  }
  lines.push('');
  lines.push(`Analyses (${doc.analyses.length}):`);
  for (const a of doc.analyses) {
    const skillTag = a.skill ? ` [skill: ${a.skill}]` : '';
    lines.push(`  - ${a.id}: ${a.title}${skillTag}`);
    lines.push(`      packages: ${a.packages.join(', ')}`);
  }
  lines.push('');
  lines.push(`Packages (${allPackages(doc).length}): ${allPackages(doc).join(', ')}`);
  return lines.join('\n');
}

function formatLookup(res, lang = 'both') {
  const lines = [];
  lines.push('Precedence:');
  for (const [i, p] of res.precedence.entries()) {
    lines.push(`  ${i + 1}. [${p.tier}] ${p.rule}`);
  }
  for (const a of res.matches) {
    lines.push('');
    const skillTag = a.skill ? `  (pipeline skill: ${a.skill})` : '';
    lines.push(`== ${a.id}: ${a.title}${skillTag} ==`);
    lines.push(`Packages: ${a.packages.join(', ')}`);
    for (const p of a.plots) {
      const srcTag = p.template ? `template:${p.template}` : p.source;
      lines.push(`  - ${p.name} [${p.role} | ${srcTag}]`);
      if (lang === 'both' || lang === 'r') lines.push(`      R:      ${p.r}`);
      if (lang === 'both' || lang === 'python') lines.push(`      Python: ${p.python}`);
      lines.push(`      Why:    ${p.why}`);
    }
  }
  lines.push('');
  lines.push(
    'Before writing any custom plot or new function, prove the gap with: node scripts/standard-plots.js check-gap ...',
  );
  return lines.join('\n');
}

function formatGapResult(res) {
  const lines = [`${res.verdict}: ${res.kind} "${res.name}" (context: ${res.context})`];
  if (res.matched_analyses.length) {
    lines.push(`Registry analyses: ${res.matched_analyses.join(', ')}`);
  }
  lines.push(`Checked: ${res.checked.join(', ') || '(none)'}`);
  lines.push(`Gap:     ${res.gap || '(none)'}`);
  if (res.failures.length) {
    lines.push('Failures:');
    for (const f of res.failures) lines.push(`  - ${f}`);
  }
  if (res.notes.length) {
    lines.push('Notes:');
    for (const n of res.notes) lines.push(`  - ${n}`);
  }
  return lines.join('\n');
}

function die(msg, code = 1) {
  console.error(msg);
  process.exit(code);
}

function main(argv = process.argv.slice(2)) {
  const [cmd, ...rest] = argv;
  if (!cmd || cmd === '-h' || cmd === '--help') {
    console.log(USAGE);
    process.exit(0);
  }

  if (cmd === 'validate') {
    const parsed = parseArgs({
      args: rest,
      allowPositionals: false,
      options: { registry: { type: 'string' } },
    });
    const regPath = parsed.values.registry
      ? path.resolve(parsed.values.registry)
      : DEFAULT_REGISTRY;
    const doc = loadRegistry(regPath);
    const problems = validateRegistry(doc, ROOT);
    if (problems.length) {
      for (const p of problems) console.error(`ERROR: ${p}`);
      process.exit(2);
    }
    console.log(
      `OK: ${doc.analyses.length} analyses, ${doc.template_forms.length} template forms, ${allPackages(doc).length} packages.`,
    );
    return;
  }

  const doc = loadRegistry();

  if (cmd === 'list') {
    const parsed = parseArgs({
      args: rest,
      allowPositionals: false,
      options: { json: { type: 'boolean', default: false } },
    });
    if (parsed.values.json) {
      console.log(
        JSON.stringify(
          {
            precedence: doc.precedence,
            template_forms: doc.template_forms,
            analyses: doc.analyses.map(a => ({
              id: a.id,
              title: a.title,
              aliases: a.aliases || [],
              skill: a.skill || null,
              packages: a.packages,
              n_plots: a.plots.length,
            })),
            packages: allPackages(doc),
          },
          null,
          2,
        ),
      );
    } else {
      console.log(formatList(doc));
    }
    return;
  }

  if (cmd === 'lookup') {
    const parsed = parseArgs({
      args: rest,
      allowPositionals: true,
      options: {
        analysis: { type: 'string' },
        package: { type: 'string' },
        lang: { type: 'string', default: 'both' },
        json: { type: 'boolean', default: false },
      },
    });
    const lang = parsed.values.lang;
    if (!['r', 'python', 'both'].includes(lang)) {
      die('--lang must be r, python, or both');
    }
    const query = parsed.positionals.join(' ').trim() || null;
    let res;
    try {
      res = lookup(doc, {
        query,
        analysis: parsed.values.analysis,
        packageName: parsed.values.package,
      });
    } catch (e) {
      die(e.message, 1);
    }
    if (res.matches.length === 0) {
      const target =
        query ||
        [
          parsed.values.analysis && `analysis=${parsed.values.analysis}`,
          parsed.values.package && `package=${parsed.values.package}`,
        ]
          .filter(Boolean)
          .join(', ');
      if (parsed.values.json) {
        console.log(JSON.stringify(res, null, 2));
      } else {
        console.error(
          `No standard-plot entry matched "${target}".\n` +
            `Run "node scripts/standard-plots.js list" to see registered analyses and packages.\n` +
            `Inspect the package's own plotting functions and templates/plots.{R,py} before writing custom code.`,
        );
      }
      process.exit(1);
    }
    if (parsed.values.json) {
      console.log(JSON.stringify(res, null, 2));
    } else {
      console.log(formatLookup(res, lang));
    }
    return;
  }

  if (cmd === 'check-gap') {
    const parsed = parseArgs({
      args: rest,
      allowPositionals: false,
      options: {
        kind: { type: 'string' },
        name: { type: 'string' },
        checked: { type: 'string' },
        gap: { type: 'string' },
        analysis: { type: 'string' },
        package: { type: 'string' },
        calls: { type: 'string' },
        scripts: { type: 'string' },
        context: { type: 'string', default: 'analysis' },
        json: { type: 'boolean', default: false },
      },
    });
    let res;
    try {
      res = checkGap(doc, {
        kind: parsed.values.kind,
        name: parsed.values.name,
        checked: parsed.values.checked,
        gap: parsed.values.gap,
        analysis: parsed.values.analysis,
        packageName: parsed.values.package,
        calls: parsed.values.calls != null ? Number(parsed.values.calls) : null,
        scripts: parsed.values.scripts != null ? Number(parsed.values.scripts) : null,
        context: parsed.values.context,
      });
    } catch (e) {
      die(`ERROR: ${e.message}`, 1);
    }
    if (parsed.values.json) {
      console.log(JSON.stringify(res, null, 2));
    } else {
      console.log(formatGapResult(res));
    }
    process.exit(res.passed ? 0 : 2);
  }

  die(`Unknown command: ${cmd}\n${USAGE}`, 1);
}

if (require.main === module) {
  try {
    main();
  } catch (e) {
    die(`ERROR: ${e.message}`, 1);
  }
}

module.exports = {
  DEFAULT_REGISTRY,
  loadRegistry,
  validateRegistry,
  allPackages,
  lookup,
  checkGap,
  formatList,
  formatLookup,
  formatGapResult,
};
