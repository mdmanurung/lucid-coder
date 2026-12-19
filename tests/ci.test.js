const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');

const workflow = fs.readFileSync(
  path.join(__dirname, '..', '.github', 'workflows', 'test.yml'),
  'utf8',
);

test('CI installs one exact claude-code version and logs it', () => {
  const installs = workflow.match(/npm i(?:nstall)? -g @anthropic-ai\/claude-code\S*/g) || [];
  assert.strictEqual(installs.length, 1, 'one install line');
  assert.match(installs[0], /@anthropic-ai\/claude-code@\d+\.\d+\.\d+$/, 'pinned to x.y.z');
  assert.match(workflow, /^\s+claude --version$/m, 'the log shows the version');
});

// The run block of the step called `name`, dedented, so a test can execute it.
function stepScript(name) {
  const lines = workflow.split('\n');
  const at = lines.findIndex(l => l.trim() === `- name: ${name}`);
  assert.ok(at >= 0, `step "${name}" exists`);
  const run = lines.findIndex((l, i) => i > at && /^\s+run: \|$/.test(l));
  const indent = lines[run].search(/\S/);
  const body = [];
  for (const l of lines.slice(run + 1)) {
    if (l.trim() && l.search(/\S/) <= indent) break;
    body.push(l);
  }
  const cut = Math.min(...body.filter(l => l.trim()).map(l => l.search(/\S/)));
  return body.map(l => l.slice(cut)).join('\n');
}

// Runs a step script with the bash flags GitHub uses for `shell: bash`.
function runStep(name, files) {
  const dir = fs.mkdtempSync(path.join(require('os').tmpdir(), 'ci-step-'));
  for (const [f, text] of Object.entries(files)) {
    fs.mkdirSync(path.dirname(path.join(dir, f)), { recursive: true });
    fs.writeFileSync(path.join(dir, f), text);
  }
  const r = require('child_process').spawnSync(
    'bash',
    ['--noprofile', '--norc', '-eo', 'pipefail', '-c', stepScript(name)],
    { cwd: dir, encoding: 'utf8' },
  );
  fs.rmSync(dir, { recursive: true, force: true });
  return { code: r.status, out: r.stdout + r.stderr };
}

test('the skills job lists each skipped test and fails on any skip', () => {
  assert.match(
    workflow,
    /python -m pytest -q -rs --no-fold-skipped -p no:cacheprovider skills \| tee pytest\.txt/,
  );
  const step = 'Fail on skipped skill tests';
  const skip = 'SKIPPED [1] skills/x/tests/test_x.py::test_r - Rscript not found\n';
  const failed = runStep(step, { 'pytest.txt': `..s\n${skip}2 passed, 1 skipped\n` });
  assert.strictEqual(failed.code, 1, failed.out);
  assert.match(
    failed.out,
    /::error::skill test skipped: skills\/x\/tests\/test_x\.py::test_r - Rscript not found/,
  );
  assert.strictEqual(runStep(step, { 'pytest.txt': '...\n3 passed\n' }).code, 0);
  assert.strictEqual(runStep(step, {}).code, 1, 'no pytest output fails');
});

test('the node job fails on a skip not named in tests/skip-baseline.txt', () => {
  const step = 'Check skipped tests against the named list';
  const tap = n =>
    `ok 1 - plain\nok 2 - needs R # SKIP R not available\n    ok 1 - nested R # SKIP\n# skip ${n}\n`;
  const listed = '# no R on the runner\nneeds R\nnested R\n';
  assert.strictEqual(
    runStep(step, { 'tap.txt': tap(2), 'tests/skip-baseline.txt': listed }).code,
    0,
  );
  const extra = runStep(step, { 'tap.txt': tap(2), 'tests/skip-baseline.txt': 'needs R\n' });
  assert.strictEqual(extra.code, 1, extra.out);
  assert.match(extra.out, /::error::skipped, not in tests\/skip-baseline\.txt: nested R/);
  assert.strictEqual(
    runStep(step, { 'tap.txt': tap(3), 'tests/skip-baseline.txt': listed }).code,
    1,
    'count mismatch',
  );
  assert.strictEqual(
    runStep(step, { 'tap.txt': 'ok 1 - plain\n', 'tests/skip-baseline.txt': listed }).code,
    1,
    'no count',
  );
  const none = runStep(step, {
    'tap.txt': 'ok 1 - plain\n# skip 0\n',
    'tests/skip-baseline.txt': listed,
  });
  assert.strictEqual(none.code, 0, none.out);
});

test('tests/skip-baseline.txt names tests, not a bare count', () => {
  const text = fs.readFileSync(path.join(__dirname, 'skip-baseline.txt'), 'utf8');
  const names = text.split('\n').filter(l => l.trim() && !l.trim().startsWith('#'));
  assert.ok(names.length > 0);
  for (const n of names) assert.doesNotMatch(n, /^\s*\d+\s*$/, `"${n}" is a count`);
});
