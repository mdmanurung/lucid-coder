// The review skill: read-only, craft modes on demand, house rules kept.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const DIR = path.join(__dirname, '..', 'skills', 'review');
const read = p => fs.readFileSync(path.join(DIR, p), 'utf8');
const skill = read('SKILL.md');

test('review grants only read-only tools', () => {
  const tools = skill.match(/^allowed-tools: (.+)$/m)[1].split(/,\s*/);
  assert.deepEqual(tools, [
    'Bash(node "${CLAUDE_PLUGIN_ROOT}/scripts/rules.js" list:*)',
    'Bash(git diff:*)',
    'Bash(git ls-files:*)',
    'Bash(git rev-parse:*)',
  ]);
  assert.match(skill, /Never edit a file\./);
});

test('review names every mode, dimension and outcome', () => {
  for (const mode of ['scientific', 'craft', 'architecture', 'documentation']) {
    assert.match(skill, new RegExp('^\\| `' + mode + '` \\|', 'm'), mode);
  }
  for (const id of ['C1', 'C2', 'C3', 'C4', 'C5']) {
    assert.match(skill, new RegExp('^\\| ' + id + ' \\|', 'm'), id);
  }
  for (const outcome of [
    'findings',
    'no-change',
    'insufficient-evidence',
    'not-applicable',
    'not-assessed',
  ]) {
    assert.ok(skill.includes('`' + outcome + '`'), outcome);
  }
  assert.match(skill, /at most the 10 most consequential findings across all modes/);
  assert.match(skill, /no composite score, no\s+letter grade/);
});

test('review keeps the approved house rules', () => {
  assert.match(skill, /three-call rule/);
  assert.match(skill, /check budget/);
  assert.match(skill, /donor is the default unit/);
  assert.match(skill, /Scripts compute, notebooks show/);
  assert.match(skill, /A finding never authorizes an edit/);
  // The rewrite skill is named without a slash command: it may be absent.
  assert.match(skill, /`lucid-coder:rewrite`[\s\S]*may be absent/);
});

test('contexts and patterns load on demand, not from SKILL.md', () => {
  const contexts = read('references/contexts.md');
  for (const ctx of ['Analysis', 'Pipeline', 'Package'])
    assert.match(contexts, new RegExp(`^## ${ctx}$`, 'm'));
  const patterns = read('references/patterns.md');
  for (let i = 1; i <= 10; i++) {
    const id = `P${String(i).padStart(2, '0')}`;
    assert.match(patterns, new RegExp(`^## ${id}: `, 'm'), id);
    assert.doesNotMatch(skill, new RegExp(`\\b${id}\\b`), `${id} content stays out of SKILL.md`);
  }
  assert.ok(
    fs.existsSync(path.join(DIR, 'tests', 'test_patterns.py')),
    'the pattern pairs have a test',
  );
});
