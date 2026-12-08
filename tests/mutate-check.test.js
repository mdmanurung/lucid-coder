// The mutation table of scripts/mutate-check.js still matches the skill
// scripts, so a release check cannot pass because an anchor went stale.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { MUTATIONS, TESTS, staleAnchors } = require('../scripts/mutate-check');

const ROOT = path.resolve(__dirname, '..');

test('every mutation anchor occurs once in its script and changes it', () => {
  assert.deepEqual(staleAnchors(), []);
  for (const m of MUTATIONS) assert.notEqual(m.old, m.new, m.what);
});

test('every skill with mutations lists test files that exist', () => {
  const skills = [...new Set(MUTATIONS.map(m => m.skill))];
  assert.deepEqual(skills.sort(), Object.keys(TESTS).sort());
  for (const [skill, args] of Object.entries(TESTS)) {
    const files = args.filter(a => a.endsWith('.py'));
    assert.ok(files.length > 0, skill);
    for (const f of files) assert.ok(fs.existsSync(path.join(ROOT, f)), f);
  }
});
