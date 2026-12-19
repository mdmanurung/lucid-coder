#!/usr/bin/env node
// Break-it-on-purpose check for the pipeline skill tests (BETTERCODE-PLAN item 12).
// Run by hand before a release, never in CI, in the env that runs the skill tests:
//   pixi run -e dev node scripts/mutate-check.js [skill ...]
//   pixi run -e dev node scripts/mutate-check.js --list
// Each mutation edits one line of a skill script in place, runs that skill's
// listed tests, and puts the file back byte for byte. A mutation the tests do
// not catch "survives". Exit 0 when every mutation is killed, 1 when one
// survives, 2 when a baseline fails, an anchor is stale or a run errors.
// Each original is also saved to .mutate-check-journal.json in the repo root
// before its edit; the next run restores from it if a hard kill skipped the
// restore, and `git status` shows the journal until then.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { spawn } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const JOURNAL = path.join(ROOT, '.mutate-check-journal.json');

// The tests each mutation is run against: the skill's conservation tests.
const TESTS = {
  'pseudobulk-de': [
    'skills/pseudobulk-de/tests/test_pseudobulk_de_inputs.py',
    '-k',
    'conserve or keeps_its_donor or reload or min_frac',
  ],
  composition: [
    'skills/composition/tests/test_composition_inputs.py',
    '-k',
    'conserve_cells or min_count',
  ],
  'sc-qc': ['skills/sc-qc/tests/test_sc_qc_inputs.py', '-k', 'conserved_per_sample'],
};

// `old` must occur exactly once in `file`; `what` names the bug it stands for.
const MUTATIONS = [
  {
    skill: 'pseudobulk-de',
    file: 'skills/pseudobulk-de/scripts/pseudobulk_de.py',
    what: 'keep samples under --min-cells',
    old: 'kept = meta["n_cells"] >= p["min_cells"]',
    new: 'kept = meta["n_cells"] >= 0',
  },
  {
    skill: 'pseudobulk-de',
    file: 'skills/pseudobulk-de/scripts/pseudobulk_de.py',
    what: 'flip >= to > in the gene detection filter',
    old: 'genes = detected >= p["min_frac"]',
    new: 'genes = detected > p["min_frac"]',
  },
  {
    skill: 'pseudobulk-de',
    file: 'skills/pseudobulk-de/scripts/pseudobulk_de.py',
    what: 'sum each sample into the wrong column',
    old: 'pd.Categorical(obs[p["sample_col"]], categories=meta.index)',
    new: 'pd.Categorical(obs[p["sample_col"]], categories=meta.index[::-1])',
  },
  {
    skill: 'pseudobulk-de',
    file: 'skills/pseudobulk-de/scripts/pseudobulk_de.py',
    what: 'measure detection over all cells, dropped samples too',
    old: 'np.asarray((counts[kept_cells] > 0).mean(axis=0))',
    new: 'np.asarray((counts > 0).mean(axis=0))',
  },
  {
    skill: 'composition',
    file: 'skills/composition/scripts/composition.py',
    what: 'keep the labels under --min-count',
    old: 'counts = counts.drop(columns=dropped)',
    new: 'counts = counts.drop(columns=[])',
  },
  {
    skill: 'composition',
    file: 'skills/composition/scripts/composition.py',
    what: 'divide by label totals, not sample totals',
    old: 'props = counts.div(counts.sum(axis=1), axis=0)',
    new: 'props = counts.div(counts.sum(axis=0), axis=1)',
  },
  {
    skill: 'composition',
    file: 'skills/composition/scripts/composition.py',
    what: 'flip < to <= in the label drop',
    old: 'totals.index[totals < p["min_count"]]',
    new: 'totals.index[totals <= p["min_count"]]',
  },
  {
    skill: 'sc-qc',
    file: 'skills/sc-qc/scripts/sc_qc.py',
    what: 'count a failed doublet twice in the removals',
    old: 'both = (per_cell["qc_status"] != "pass") & per_cell["predicted_doublet"]',
    new: 'both = (per_cell["qc_status"] != "pass") & ~per_cell["predicted_doublet"]',
  },
  {
    skill: 'sc-qc',
    file: 'skills/sc-qc/scripts/sc_qc.py',
    what: 'write every cell to the filtered h5ad',
    old: 'filtered = adata[obs.index[obs["kept"]]].copy()',
    new: 'filtered = adata[obs.index].copy()',
  },
];

// Problems with the table itself: a stale anchor, or a skill with no tests listed.
function staleAnchors(mutations = MUTATIONS) {
  return mutations.flatMap(m => {
    const n = fs.readFileSync(path.join(ROOT, m.file), 'utf8').split(m.old).length - 1;
    const out = n === 1 ? [] : [`${m.file}: "${m.old}" occurs ${n} times, not once`];
    return TESTS[m.skill] ? out : [...out, `${m.skill}: no tests listed`];
  });
}

function restoreJournal() {
  if (!fs.existsSync(JOURNAL)) return;
  const { file, original } = JSON.parse(fs.readFileSync(JOURNAL, 'utf8'));
  fs.writeFileSync(path.join(ROOT, file), Buffer.from(original, 'base64'));
  fs.unlinkSync(JOURNAL);
  console.log(`restored ${file} from the journal of an interrupted run`);
}

let child = null;
let current = null; // { file, bytes } while a file is mutated

function restore() {
  if (!current) return;
  const target = path.join(ROOT, current.file);
  fs.writeFileSync(target, current.bytes);
  if (sha(fs.readFileSync(target)) !== sha(current.bytes))
    throw new Error(`could not restore ${current.file}`);
  fs.rmSync(JOURNAL, { force: true });
  current = null;
}

for (const sig of ['SIGINT', 'SIGTERM', 'SIGHUP']) {
  process.on(sig, () => {
    if (child) child.kill('SIGTERM');
    restore();
    console.error(`\n${sig}: stopped; every mutated file is restored`);
    process.exit(130);
  });
}

function pytest(args) {
  return new Promise(resolve => {
    const t0 = Date.now();
    child = spawn('python', ['-m', 'pytest', '-q', '-x', '-p', 'no:cacheprovider', ...args], {
      cwd: ROOT,
      env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' },
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    let out = '';
    child.stdout.on('data', d => {
      out += d;
    });
    child.stderr.on('data', d => {
      out += d;
    });
    child.on('close', code => {
      child = null;
      resolve({ code, out, s: Math.round((Date.now() - t0) / 1000) });
    });
  });
}

async function mutate(m) {
  const target = path.join(ROOT, m.file);
  const bytes = fs.readFileSync(target);
  fs.writeFileSync(JOURNAL, JSON.stringify({ file: m.file, original: bytes.toString('base64') }));
  current = { file: m.file, bytes };
  try {
    fs.writeFileSync(target, bytes.toString('utf8').replace(m.old, m.new));
    return await pytest(TESTS[m.skill]);
  } finally {
    restore();
  }
}

async function main(argv) {
  restoreJournal();
  if (argv.includes('--list')) {
    for (const m of MUTATIONS) console.log(`${m.skill}\t${m.what}\t${m.file}`);
    return 0;
  }
  const skills = argv.length ? argv : Object.keys(TESTS);
  const unknown = skills.filter(s => !TESTS[s]);
  if (unknown.length) {
    console.error(`no mutations for: ${unknown.join(' ')}`);
    return 2;
  }
  const chosen = MUTATIONS.filter(m => skills.includes(m.skill));
  const stale = staleAnchors(chosen);
  if (stale.length) {
    console.error(stale.join('\n'));
    return 2;
  }
  const before = Object.fromEntries(
    [...new Set(chosen.map(m => m.file))].map(f => [f, sha(fs.readFileSync(path.join(ROOT, f)))]),
  );

  const rows = [];
  for (const skill of skills) {
    const base = await pytest(TESTS[skill]);
    if (base.code !== 0) {
      console.error(
        `${skill}: the tests fail before any mutation (exit ${base.code})\n${base.out}`,
      );
      return 2;
    }
    console.log(`${skill}: baseline passes (${base.s} s)`);
    for (const m of chosen.filter(x => x.skill === skill)) {
      const r = await mutate(m);
      const result = r.code === 1 ? 'killed' : r.code === 0 ? 'SURVIVED' : `error (exit ${r.code})`;
      rows.push({ skill, what: m.what, result });
      console.log(`${skill}: ${result}: ${m.what} (${r.s} s)`);
      if (!['killed', 'SURVIVED'].includes(result))
        console.log(r.out.split('\n').slice(-15).join('\n'));
    }
  }
  const changed = Object.entries(before).filter(
    ([f, h]) => sha(fs.readFileSync(path.join(ROOT, f))) !== h,
  );
  if (changed.length) {
    console.error(`not restored: ${changed.map(([f]) => f).join(' ')}`);
    return 2;
  }
  const n = k => rows.filter(r => r.result === k).length;
  console.log(
    `\n${n('killed')} killed, ${n('SURVIVED')} survived, ${rows.length - n('killed') - n('SURVIVED')} errors; every file restored`,
  );
  if (rows.some(r => !['killed', 'SURVIVED'].includes(r.result))) return 2;
  return n('SURVIVED') ? 1 : 0;
}

if (require.main === module) {
  main(process.argv.slice(2)).then(
    code => process.exit(code),
    err => {
      try {
        restore();
      } finally {
        console.error(err.stack);
        process.exit(2);
      }
    },
  );
}

module.exports = { MUTATIONS, TESTS, staleAnchors };
