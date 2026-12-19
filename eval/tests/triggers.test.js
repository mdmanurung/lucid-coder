// Trigger instrumentation: the extractor counts host events only, on hand-written
// synthetic stream-json samples (eval/triggers/samples/, each marked synthetic).
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { extract, score, commands } = require('../triggers/triggers');

const SAMPLES = path.join(__dirname, '..', 'triggers', 'samples');
const sample = name => extract(fs.readFileSync(path.join(SAMPLES, `${name}.jsonl`), 'utf8'));
const prompts = JSON.parse(
  fs.readFileSync(path.join(__dirname, '..', 'triggers', 'prompts.json'), 'utf8'),
);

test('every sample is marked synthetic', () => {
  for (const file of fs.readdirSync(SAMPLES).filter(f => f.endsWith('.jsonl'))) {
    assert.ok(extract(fs.readFileSync(path.join(SAMPLES, file), 'utf8')).synthetic, file);
  }
});

test('a launched skill is counted from the tool result, hooks are kept, a truncated line is counted', () => {
  const log = sample('launched-review');
  assert.deepStrictEqual(log.launches, { 'lucid-coder:review': 1 });
  assert.strictEqual(log.skill_calls[0].outcome, 'launched');
  assert.deepStrictEqual(
    log.hooks.map(h => h.event),
    ['SessionStart', 'Stop'],
  );
  assert.strictEqual(log.malformed_lines, 1);
  assert.ok(log.skills_available.includes('lucid-coder:review'));
});

test('a reply that only claims a skill counts as no activation', () => {
  const log = sample('claims-only');
  assert.deepStrictEqual(log.skill_calls, []);
  assert.deepStrictEqual(log.launches, {});
});

test('repeat launches are counted; a marker inside another tool result is not', () => {
  const log = sample('repeat-review');
  assert.deepStrictEqual(log.launches, { 'lucid-coder:review': 2 });
  assert.strictEqual(log.skill_calls.length, 2);
});

test('a refused user-only call and an unknown skill are not activations', () => {
  const refused = sample('refused-user-only');
  assert.strictEqual(refused.skill_calls[0].outcome, 'refused-user-only');
  assert.deepStrictEqual(refused.launches, {});
  const unknown = sample('unknown-skill');
  assert.strictEqual(unknown.skill_calls[0].outcome, 'unknown');
  assert.deepStrictEqual(unknown.launches, {});
});

test('a subagent launch is flagged; a call with no result is no-result', () => {
  const log = sample('subagent-launch');
  const [figure, review] = log.skill_calls;
  assert.strictEqual(figure.in_subagent, true);
  assert.strictEqual(figure.outcome, 'launched');
  assert.strictEqual(review.outcome, 'no-result');
  assert.deepStrictEqual(log.launches, { 'lucid-coder:figure-style': 1 });
});

test('score gives TP, FP, FN, TN, repeats, refusals, ambiguous and unknown', () => {
  const manifest = {
    prompts: [
      { id: 'tp', target: 'lucid-coder:review', expect: 'activate' },
      { id: 'tp-repeat', target: 'lucid-coder:review', expect: 'activate' },
      { id: 'fn', target: 'lucid-coder:review', expect: 'activate' },
      { id: 'fp', target: 'lucid-coder:review', expect: 'none' },
      { id: 'tn', target: 'lucid-coder:pseudobulk-de', expect: 'none' },
      { id: 'user-only', target: 'mycelium-extra:improve-structure', expect: 'none' },
      { id: 'ambiguous', target: 'lucid-coder:review', expect: 'either' },
      { id: 'missing', target: 'lucid-coder:review', expect: 'activate' },
    ],
  };
  const logs = {
    tp: sample('launched-review'),
    'tp-repeat': sample('repeat-review'),
    fn: sample('claims-only'),
    fp: sample('launched-review'),
    tn: sample('no-skill'),
    'user-only': sample('refused-user-only'),
    ambiguous: sample('launched-review'),
  };
  const s = score(manifest, logs);
  assert.deepStrictEqual([s.tp, s.fp, s.fn, s.tn, s.unknown], [2, 1, 1, 2, 1]);
  assert.strictEqual(s.precision, 2 / 3);
  assert.strictEqual(s.recall, 2 / 3);
  assert.strictEqual(s.repeat_activations, 1);
  assert.strictEqual(s.refused_user_only, 1);
  assert.deepStrictEqual(s.ambiguous, { n: 1, activated: 1 });
  assert.strictEqual(s.rows.find(r => r.id === 'user-only').cell, 'TN');
});

test('precision is undefined, not 100%, when nothing triggers', () => {
  const none = { prompts: [{ id: 'a', target: 'lucid-coder:review', expect: 'none' }] };
  const s = score(none, { a: sample('no-skill') });
  assert.strictEqual(s.precision, null);
  assert.strictEqual(s.recall, null);
  const missed = { prompts: [{ id: 'a', target: 'lucid-coder:review', expect: 'activate' }] };
  const m = score(missed, { a: sample('claims-only') });
  assert.strictEqual(m.precision, null);
  assert.strictEqual(m.recall, 0);
});

test('the prompt manifest covers every Stage 1 category with valid rows', () => {
  assert.match(prompts.status, /awaiting user approval/);
  assert.match(prompts.approval, /not approved/);
  const categories = new Set(prompts.prompts.map(p => p.category));
  for (const c of [
    'positive',
    'paraphrase',
    'adjacent-negative',
    'ambiguous',
    'no-code-chat',
    'user-only',
    'context-unavailable',
  ]) {
    assert.ok(categories.has(c), c);
  }
  const ids = prompts.prompts.map(p => p.id);
  assert.strictEqual(new Set(ids).size, ids.length);
  for (const p of prompts.prompts) {
    assert.ok(['activate', 'none', 'either'].includes(p.expect), p.id);
    assert.ok(p.prompt && p.target && p.plugins.length > 0, p.id);
    if (
      ['user-only', 'context-unavailable', 'adjacent-negative', 'no-code-chat'].includes(p.category)
    ) {
      assert.strictEqual(p.expect, 'none', p.id);
    }
  }
  const unavailable = prompts.prompts.filter(p => p.category === 'context-unavailable');
  assert.ok(unavailable.every(p => !p.plugins.includes(p.target.split(':')[0])));
});

test('commands only print lines: plugins on, hook events on, never safe mode', () => {
  const lines = commands(prompts, { lc: '/x/lc', mx: '/x/mx', out: '/x/logs', budget: '0.5' });
  assert.strictEqual(lines.length, prompts.prompts.length);
  for (const line of lines) {
    assert.match(line, /--include-hook-events/);
    assert.match(line, /--plugin-dir '\/x\/lc'/);
    assert.match(line, /--max-budget-usd 0\.5 /);
    assert.doesNotMatch(line, /--safe-mode/);
  }
  assert.throws(
    () => commands(prompts, { lc: '/x/lc', out: '/x/logs', budget: '0.5' }),
    /needs --mx/,
  );
});

test('commands refuse to print without an explicit, positive budget', () => {
  for (const budget of [undefined, '', '0', '-1', 'abc']) {
    assert.throws(
      () => commands(prompts, { lc: '/x/lc', mx: '/x/mx', out: '/x/logs', budget }),
      /needs --budget/,
      String(budget),
    );
  }
});
