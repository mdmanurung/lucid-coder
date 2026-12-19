#!/usr/bin/env node
// Builds a side-by-side review page: one panel per analysis step, the four arms as
// columns, shuffled per panel so position never names an arm. Optional human-corpus
// panels (four repos per step) follow. The reader picks a column and says why.
// The arm key and the seed go to <out-dir>-key/, a sibling of the shareable folder; eval/results/ is gitignored.
// Usage: node eval/side-by-side.js <results-dir> <out-dir> [--rep 1] [--arms A,D] [--tasks 02,04] [--whole] [--notes notes.json] [--human panels.json] [--seed N]
// --whole compares whole scripts instead of banner sections.
// --seed N rebuilds the same column order; without it a seed is drawn and written to <out-dir>-key/side-by-side-meta.json.
// --tasks takes exact ids: 02 is 02_*, not 02py_* or 02b_*; an id that matches no run is an error.
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { findScript } = require('./score');

// Banner text -> section; the first match wins, so "filter, normalise, fit" is fit.
const SECTIONS = [
  ['fit', 'Fit the model', /model|fit|test|edger|limma|normali[sz]/i],
  ['figure', 'Figures in the script', /figure|plot/i],
  ['write', 'Write outputs', /write|output|reproduc|session|json/i],
  ['report', 'Report text in the script', /report/i],
  ['load', 'Load inputs', /load|read|input/i],
  ['prep', 'Filter and aggregate', /filter|aggregat|pseudobulk|sum|donor|cell/i],
  ['setup', 'Header, parameters, arguments', /./],
];
const BANNER = /^#.*(-{4,}|={4,})\s*$/;

function splitScript(code) {
  const parts = {};
  let key = 'setup';
  for (const line of code.split('\n')) {
    if (BANNER.test(line))
      key = SECTIONS.find(([, , re]) => re.test(line.replace(/[-=#]/g, ' ')))[0];
    (parts[key] ??= []).push(line);
  }
  return Object.fromEntries(Object.entries(parts).map(([k, v]) => [k, v.join('\n').trim()]));
}

// A notebook shown as text: markdown cells as quoted blocks, code cells as they are.
function notebookText(file) {
  const nb = JSON.parse(fs.readFileSync(file, 'utf8'));
  return nb.cells
    .map(cell => {
      const src = [].concat(cell.source).join('');
      const tags = cell.metadata?.tags?.length ? ` [${cell.metadata.tags.join(', ')}]` : '';
      return cell.cell_type === 'markdown'
        ? `## ── markdown ──\n${src
            .split('\n')
            .map(l => '#> ' + l)
            .join('\n')}`
        : `## ── code${tags} ──\n${src}`;
    })
    .join('\n\n');
}

function markdownSection(file, heading) {
  const text = fs.readFileSync(file, 'utf8');
  const m = text.match(
    new RegExp(`^## +${heading}[^\\n]*\\n([\\s\\S]*?)(?=^## |(?![\\s\\S]))`, 'm'),
  );
  return m ? `## ${heading}\n${m[1].trim()}` : '';
}

// mulberry32: a seeded generator returning numbers in [0, 1), so a page can be rebuilt from its seed.
function makeRng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const shuffle = (xs, rand) =>
  xs
    .map(x => [rand(), x])
    .sort((a, b) => a[0] - b[0])
    .map(([, x]) => x);
const LABELS = ['W', 'X', 'Y', 'Z'];

// One task's runs, one per arm, as panels. Several tasks in one folder get task-prefixed ids.
function armPanels(resultsDir, rep, arms, onlyTasks, whole, seed = crypto.randomInt(2 ** 31)) {
  const rand = makeRng(seed);
  for (const arm of arms)
    if (!/^[A-Z]$/.test(arm)) throw new Error(`arm "${arm}" is not a single capital letter`);
  const taskOf = run => run.replace(/_[A-Z]_r\d+$/, '');
  const inRep = fs
    .readdirSync(resultsDir)
    .filter(d => new RegExp(`_[${arms.join('')}]_r${rep}$`).test(d));
  // 02 selects the task id 02 (02_*) or the full name 02_metadata-join; never 02py_* or 02b_*.
  const wanted = (task, id) => task === id || task.startsWith(id + '_');
  for (const id of onlyTasks || []) {
    if (!inRep.some(d => wanted(taskOf(d), id))) {
      throw new Error(
        `--tasks ${id} matches no run at rep ${rep} for arms ${arms}; tasks found: ${[...new Set(inRep.map(taskOf))].join(', ')}`,
      );
    }
  }
  const runs = inRep.filter(d => !onlyTasks || onlyTasks.some(id => wanted(taskOf(d), id))).sort();
  const skipped = [...new Set(inRep.map(taskOf))].filter(t => !runs.some(r => taskOf(r) === t));
  if (onlyTasks && skipped.length)
    console.error(`side-by-side.js: not selected: ${skipped.join(', ')}`);
  const tasks = [...new Set(runs.map(taskOf))];
  const key = [];
  const panels = [];
  for (const task of tasks) {
    const taskRuns = runs.filter(run => run.startsWith(task + '_'));
    if (taskRuns.length !== arms.length)
      throw new Error(`${task}: expected arms ${arms} at rep ${rep}, found ${taskRuns.length}`);
    const pieces = Object.fromEntries(
      taskRuns.map(run => {
        const repo = path.join(resultsDir, run, 'repo');
        const script = path.join(repo, findScript(repo));
        const dir = path.dirname(script);
        const nb = fs.readdirSync(dir).find(f => f.endsWith('.ipynb'));
        const skillMd = path.join(dir, 'SKILL.md');
        const code = fs.readFileSync(script, 'utf8');
        return [
          run,
          {
            ...splitScript(code),
            whole: code.trim(),
            notebook: nb ? notebookText(path.join(dir, nb)) : '',
            workflow: fs.existsSync(skillMd) ? markdownSection(skillMd, 'Workflow') : '',
          },
        ];
      }),
    );
    // A script without banners puts everything in setup, so its other columns would be empty:
    // compare that task as whole scripts instead.
    const bannerless = taskRuns.some(
      run =>
        Object.keys(pieces[run]).filter(k => k !== 'setup' && SECTIONS.some(([id]) => id === k))
          .length === 0,
    );
    // Whole-script mode still shows the notebook and SKILL.md workflow as their own panels.
    const extras = [
      ['notebook', 'Report notebook', 'r'],
      ['workflow', 'SKILL.md: Workflow section', 'markdown'],
    ];
    const steps =
      whole || bannerless
        ? [['whole', 'Whole script', 'r'], ...extras]
        : [
            // Script order, not the keyword priority of SECTIONS.
            ...['setup', 'load', 'prep', 'fit', 'figure', 'write', 'report'].map(id => [
              id,
              SECTIONS.find(s => s[0] === id)[1],
              'r',
            ]),
            ['notebook', 'Report notebook', 'r'],
            ['workflow', 'SKILL.md: Workflow section', 'markdown'],
          ];
    const prefix = tasks.length > 1 ? task.replace(/_.*/, '') : 'arm';
    const language = taskRuns.some(run => /py_/.test(run)) ? 'python' : 'r';
    // A step only some versions have would compare code against an empty column; skip it.
    for (const [id, title, lang] of steps.filter(([id]) =>
      taskRuns.every(run => pieces[run][id]),
    )) {
      const taskTitle = tasks.length > 1 ? `${task.replace(/_/, ' ').replace(/-/g, ' ')}: ` : '';
      panels.push({
        id: `${prefix}_${id}`,
        task,
        group: 'arms',
        title: taskTitle + title,
        language: lang === 'r' ? language : lang,
        columns: taskRuns.map(run => ({ run, code: pieces[run][id] || '(nothing in this step)' })),
      });
    }
  }
  // Two arms: within each task the first arm is on the left in half the panels, in a random
  // order. An odd task gives its extra left slot to alternate arms, so the pooled count stays
  // within one. Four arms: shuffle each panel.
  let extraToFirst = rand() < 0.5;
  const left = new Map();
  for (const task of tasks) {
    const mine = panels.filter(p => p.task === task);
    const n = mine.length;
    const nLeft = extraToFirst ? Math.ceil(n / 2) : Math.floor(n / 2);
    const flags = shuffle(
      mine.map((_, i) => i < nLeft),
      rand,
    );
    mine.forEach((p, i) => left.set(p, flags[i]));
    if (n % 2) extraToFirst = !extraToFirst;
  }
  for (const p of panels) {
    const order =
      arms.length !== 2
        ? shuffle(p.columns, rand)
        : left.get(p)
          ? p.columns
          : [...p.columns].reverse();
    delete p.task;
    p.columns = order.map(({ run, code }, i) => {
      key.push([p.id, LABELS[i], run, run.match(/_([A-D])_r\d+$/)[1]]);
      return { label: LABELS[i], code };
    });
  }
  return { panels, key, seed };
}

function humanPanels(file, rand) {
  return JSON.parse(fs.readFileSync(file, 'utf8')).panels.map(p => ({
    id: `human_${p.id}`,
    group: 'human',
    title: p.title,
    language: p.language,
    columns: shuffle(p.snippets, rand).map((s, i) => ({
      label: LABELS[i],
      code: s.code,
      // Shown only after the reader saves a pick.
      source: `${s.repo}: ${s.path}${s.cell != null ? ` cell ${s.cell}` : `:${s.start_line}-${s.end_line}`}`,
    })),
  }));
}

function main() {
  const argv = process.argv.slice(2);
  const opt = name => (argv.includes(name) ? argv[argv.indexOf(name) + 1] : null);
  const [resultsDir, outDir] = argv;
  if (!resultsDir || !outDir) {
    console.error(
      'usage: node eval/side-by-side.js <results-dir> <out-dir> [--rep 1] [--arms A,D] [--tasks 02,04] [--whole] [--notes notes.json] [--human panels.json] [--seed N]',
    );
    process.exit(1);
  }
  // --arms A,D gives a two-column head-to-head; each arm is on the left in half the panels.
  const seed = opt('--seed') ? Number(opt('--seed')) : crypto.randomInt(2 ** 31);
  const { panels, key } = armPanels(
    resultsDir,
    opt('--rep') || '1',
    (opt('--arms') || 'A,B,C,D').split(','),
    opt('--tasks')?.split(','),
    argv.includes('--whole'),
    seed,
  );
  const human = opt('--human') ? humanPanels(opt('--human'), makeRng(seed + 1)) : [];
  // --notes file.json: {panelId: text} shown under a panel title, e.g. a scope statement.
  const notes = opt('--notes') ? JSON.parse(fs.readFileSync(opt('--notes'), 'utf8')) : {};
  for (const p of panels) if (notes[p.id]) p.note = notes[p.id];
  fs.mkdirSync(outDir, { recursive: true });
  const template = fs.readFileSync(path.join(__dirname, 'side-by-side.html'), 'utf8');
  // A neutral id for the page's storage keys; the results-dir name stays out of the shareable file.
  const pageId =
    'sbs-' +
    crypto
      .createHash('sha256')
      .update(`${path.basename(path.resolve(resultsDir))}:${seed}`)
      .digest('hex')
      .slice(0, 10);
  const data = JSON.stringify({ source: pageId, panels: [...panels, ...human] }).replace(
    /</g,
    '\\u003c',
  );
  fs.writeFileSync(
    path.join(outDir, 'side-by-side.html'),
    template.replace('/*DATA*/null', () => data),
  );
  // The key and the seed rebuild which arm is where, so they stay out of the folder that is shared.
  const keyDir = `${path.resolve(outDir)}-key`;
  fs.mkdirSync(keyDir, { recursive: true });
  fs.writeFileSync(
    path.join(keyDir, 'side-by-side-key.tsv'),
    ['panel\tcolumn\trun_id\tarm', ...key.map(r => r.join('\t'))].join('\n') + '\n',
  );
  fs.writeFileSync(
    path.join(keyDir, 'side-by-side-meta.json'),
    JSON.stringify({ seed, args: argv }, null, 2) + '\n',
  );
  console.log(`side-by-side.js: key and seed -> ${keyDir} (keep it out of the shared folder)`);
  console.log(
    `side-by-side.js: ${panels.length} arm panels, ${human.length} human panels -> ${outDir}`,
  );
}

if (require.main === module) {
  try {
    main();
  } catch (e) {
    console.error(`side-by-side.js: ${e.message}`);
    process.exit(1);
  }
}

module.exports = { splitScript, notebookText, markdownSection, armPanels, makeRng };
