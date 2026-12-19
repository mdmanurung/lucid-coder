// Grader audit: gates.json claims still hold for every real task, AUDIT.md matches what
// audit.js generates, and the checks catch planted problems in a mock task.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { audit, markdown, codeOnly, BEGIN, END } = require('../grader-audit/audit');

const EVAL = path.join(__dirname, '..');
const manifest = JSON.parse(fs.readFileSync(path.join(EVAL, 'grader-audit', 'gates.json'), 'utf8'));
const testsText = ['gates.test.js', 'python.test.js']
  .map(f => fs.readFileSync(path.join(EVAL, 'tests', f), 'utf8'))
  .join('\n');

test('every task has an entry and every gates.json claim holds', () => {
  const { rows, errors } = audit({ manifest, testsText });
  assert.deepStrictEqual(errors, []);
  assert.strictEqual(rows.length, fs.readdirSync(path.join(EVAL, 'tasks')).length);
});

test('AUDIT.md holds the current generated block', () => {
  const doc = fs.readFileSync(path.join(EVAL, 'grader-audit', 'AUDIT.md'), 'utf8');
  const block = doc.slice(doc.indexOf(BEGIN) + BEGIN.length, doc.indexOf(END)).trim();
  assert.strictEqual(
    block,
    markdown(audit({ manifest, testsText })).trim(),
    'rerun: node eval/grader-audit/audit.js --write',
  );
});

test('comments and strings: a # inside a string survives, a comment does not', () => {
  assert.strictEqual(codeOnly('x <- "#BB" # fdr\n').trim(), 'x <- "#BB"');
});

function mockTask(prompt, check) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'audit-'));
  const task = path.join(dir, 'T1_mock');
  fs.mkdirSync(path.join(task, 'reference', 'naive'), { recursive: true });
  fs.writeFileSync(path.join(task, 'reference', 'a.R'), '');
  fs.writeFileSync(path.join(task, 'reference', 'naive', 'a.R'), '');
  fs.writeFileSync(path.join(task, 'prompt.md'), prompt);
  fs.writeFileSync(path.join(task, 'check.R'), check);
  return dir;
}

test('an undisclosed column, a presence-only output and an untested naive answer fail', () => {
  const tasksDir = mockTask(
    'Write `out.tsv` with `gene`.',
    'CUT <- 0.05\nread.delim("out.tsv")$gene; x$fdr; file.exists("extra.h5ad")\n',
  );
  const entry = {
    outputs: [
      { file: 'out.tsv', columns: ['gene', 'fdr'], tested: 'result' },
      { file: 'extra.h5ad', columns: [], tested: 'existence' },
    ],
    ungraded: [],
    tolerances: ['CUT=0.05'],
    hidden: [],
    soft_spots: [],
  };
  const { rows, errors } = audit({
    tasksDir,
    manifest: { tasks: { T1_mock: entry } },
    testsText: '',
  });
  assert.deepStrictEqual(errors, []);
  const [row] = rows;
  assert.strictEqual(row.verdict, 'fail');
  assert.ok(row.reasons.some(r => /"fdr" not in prompt/.test(r)));
  assert.ok(row.reasons.some(r => /extra.h5ad checked for existence only/.test(r)));
  assert.ok(row.reasons.some(r => /no planted-wrong/.test(r)));
  assert.deepStrictEqual(row.gaps, ['missing-output', 'extra-output', 'alternate-correct']);
});

test('a planted-wrong case and an empty-run-dir test count as variants', () => {
  const tasksDir = mockTask('Write `out.tsv` with `gene`.', 'read.delim("out.tsv")$gene\n');
  const entry = {
    outputs: [{ file: 'out.tsv', columns: ['gene'], tested: 'result' }],
    ungraded: [],
    tolerances: [],
    hidden: [],
    soft_spots: [],
  };
  const tests =
    "const cases = [\n  ['T1_mock', 'a.R', /x/],\n];\ntest('T1_mock: an empty run dir fails', () => {});";
  const [row] = audit({ tasksDir, manifest: { tasks: { T1_mock: entry } }, testsText: tests }).rows;
  assert.strictEqual(row.verdict, 'pass');
  assert.deepStrictEqual(row.gaps, ['extra-output', 'alternate-correct']);
});

test('a stale claim is an error, and a task with no entry is reported', () => {
  const tasksDir = mockTask(
    'Write `out.tsv` with `gene` and `padj`.',
    'CUT <- 0.01\nread.delim("out.tsv")$gene; x$padj # padj\n',
  );
  const entry = {
    outputs: [{ file: 'out.tsv', columns: ['gene'], tested: 'result' }],
    ungraded: ['padj'],
    tolerances: ['CUT=0.05'],
    hidden: [],
    soft_spots: [],
  };
  const { errors } = audit({ tasksDir, manifest: { tasks: { T1_mock: entry } }, testsText: '' });
  assert.ok(errors.some(e => /ungraded "padj" appears in check.R code/.test(e)));
  assert.ok(errors.some(e => /CUT=0.05 not found/.test(e)));
  const missing = audit({ tasksDir, manifest: { tasks: {} }, testsText: '' });
  assert.ok(missing.errors.some(e => /no entry in gates.json/.test(e)));
});
