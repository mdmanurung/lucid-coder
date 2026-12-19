const test = require('node:test');
const assert = require('node:assert');
const { reviewFingerprint, reviewDue } = require('../hooks/fingerprint');

const base = {
  mode: 'standard',
  sources: { 'scripts/01_fit.R': 'aaa', 'scripts/02_plot.R': 'bbb' },
  plan: 'p1',
  check: 'c1',
  context: 'x1',
};

test('the fingerprint is exact and ignores file order', () => {
  const fp = reviewFingerprint(base);
  assert.match(fp, /^[0-9a-f]{64}$/);
  assert.strictEqual(reviewFingerprint({ ...base }), fp);
  const reordered = { 'scripts/02_plot.R': 'bbb', 'scripts/01_fit.R': 'aaa' };
  assert.strictEqual(reviewFingerprint({ ...base, sources: reordered }), fp);
});

test('a change to mode, source, plan, check or context invalidates it', () => {
  const fp = reviewFingerprint(base);
  const changed = [
    { mode: 'rigorous' },
    { sources: { ...base.sources, 'scripts/01_fit.R': 'aab' } },
    { sources: { ...base.sources, 'scripts/03_new.R': 'ccc' } },
    { sources: { 'scripts/01_fit.R': 'aaa' } },
    { plan: 'p2' },
    { check: 'c2' },
    { context: 'x2' },
  ];
  const fps = changed.map(c => reviewFingerprint({ ...base, ...c }));
  for (const [i, other] of fps.entries())
    assert.notStrictEqual(other, fp, JSON.stringify(changed[i]));
  assert.strictEqual(new Set(fps).size, fps.length, 'every change gives its own fingerprint');
});

test('one review per fingerprint per session', () => {
  const fp = reviewFingerprint(base);
  assert.strictEqual(reviewDue(fp, []), true);
  assert.strictEqual(reviewDue(fp), true);
  assert.strictEqual(reviewDue(fp, [fp]), false);
  assert.strictEqual(reviewDue(fp, new Set([fp])), false);
  const edited = reviewFingerprint({ ...base, check: 'c2' });
  assert.strictEqual(reviewDue(edited, [fp]), true, 'a new fingerprint is due again');
});

test('a fingerprint needs a mode', () => {
  assert.throws(() => reviewFingerprint({ sources: base.sources }), /needs a mode/);
});
