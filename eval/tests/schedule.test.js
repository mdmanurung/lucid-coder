// Randomized-block schedule: seeded, complete blocks, balanced positions, family split,
// and no confirmation manifest from this worktree.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { schedule, tsv, warnings, tsvPath } = require('../schedule/schedule');

const DIR = path.join(__dirname, '..', 'schedule');
const spec = (over = {}) => ({
  set: 'development',
  seed: 7,
  arms: ['A', 'B', 'C'],
  models: ['m1', 'm2'],
  replicates: 3,
  tasks: [
    { id: 't1', family: 'f1' },
    { id: 't2', family: 'f1' },
    { id: 't3', family: 'f2' },
  ],
  held_out_families: ['f9'],
  ...over,
});

test('same seed, same schedule; another seed, another order', () => {
  assert.deepStrictEqual(schedule(spec()), schedule(spec()));
  assert.notDeepStrictEqual(
    schedule(spec()).map(r => r.arm),
    schedule(spec({ seed: 8 })).map(r => r.arm),
  );
});

test('every block runs every arm once, and every arm takes every position equally', () => {
  const rows = schedule(spec());
  const blocks = Map.groupBy(rows, r => r.block);
  assert.strictEqual(blocks.size, 3 * 2 * 3);
  for (const b of blocks.values())
    assert.deepStrictEqual(b.map(r => r.arm).sort(), ['A', 'B', 'C']);
  for (const [, cell] of Map.groupBy(rows, r => `${r.task}|${r.model}`)) {
    const counts = {};
    for (const r of cell)
      counts[`${r.arm}@${r.position}`] = (counts[`${r.arm}@${r.position}`] || 0) + 1;
    assert.strictEqual(Object.keys(counts).length, 9);
    assert.ok(Object.values(counts).every(n => n === 1));
  }
});

test('the split is by family: a held-out family task is refused', () => {
  const s = spec({ tasks: [...spec().tasks, { id: 't9', family: 'f9' }] });
  assert.throws(() => schedule(s), /held-out family: t9/);
  assert.throws(() => schedule(spec({ tasks: [{ id: 't1' }] })), /without a family/);
});

test('no confirmation manifest, no unseeded run, no duplicate task', () => {
  assert.throws(
    () => schedule(spec({ set: 'confirmation' })),
    /outside every implementer worktree/,
  );
  assert.throws(() => schedule(spec({ seed: undefined })), /seed/);
  assert.throws(
    () =>
      schedule(
        spec({
          tasks: [
            { id: 't1', family: 'f1' },
            { id: 't1', family: 'f1' },
          ],
        }),
      ),
    /duplicate/,
  );
  assert.throws(() => schedule(spec({ arms: ['A'] })), /two or more/);
});

test('the committed draft development manifest matches its spec and every eval task', () => {
  const draft = JSON.parse(fs.readFileSync(path.join(DIR, 'pilot-development.json'), 'utf8'));
  assert.strictEqual(draft.set, 'development');
  assert.match(draft.status, /DRAFT/);
  for (const k of ['seed', 'arms', 'models', 'replicates', 'tasks', 'held_out_families'])
    assert.match(draft.placeholders[k], /^placeholder/, k);
  assert.strictEqual(
    tsvPath(path.join(DIR, 'pilot-development.json'), draft),
    path.join(DIR, 'pilot-development.placeholder.tsv'),
  );
  assert.strictEqual(
    fs.readFileSync(path.join(DIR, 'pilot-development.placeholder.tsv'), 'utf8'),
    tsv(schedule(draft)),
  );
  assert.ok(!fs.existsSync(path.join(DIR, 'pilot-development.tsv')));
  assert.deepStrictEqual(
    draft.tasks.map(t => t.id).sort(),
    fs.readdirSync(path.join(__dirname, '..', 'tasks')).sort(),
  );
  assert.ok(!fs.readdirSync(DIR).some(f => /confirm/i.test(f)));
});

test('an empty held-out list and placeholder values are warned about', () => {
  assert.deepStrictEqual(warnings(spec()), []);
  assert.match(warnings(spec({ held_out_families: [] })).join('\n'), /held_out_families is empty/);
  assert.match(
    warnings(spec({ placeholders: { seed: 'placeholder' } })).join('\n'),
    /placeholder values, not approved: seed/,
  );
  assert.strictEqual(tsvPath('a/b.json', spec()), 'a/b.tsv');
});
