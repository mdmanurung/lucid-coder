// Numbers the docs quote equal the numbers on disk: the pipeline skill count,
// the learned-rule budget, and the rule-file sizes and caps.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '..');
const read = p => fs.readFileSync(path.join(ROOT, p), 'utf8');
const { LEARNED_BUDGET } = require('../hooks/lib');

// Current docs. Dated records (CHANGELOG entries, PLAN.md, BENCH.md, HANDOFF
// run logs) keep the numbers of their day and are left out, except HANDOFF's
// cap line, which the caps test below reads.
const DOCS = [
  'README.md',
  'AGENTS.md',
  'ROADMAP.md',
  'docs/pipeline-skills.md',
  '.github/workflows/test.yml',
  ...fs
    .readdirSync(path.join(ROOT, 'site'))
    .filter(f => f.endsWith('.qmd'))
    .map(f => `site/${f}`),
];

const num = s => Number(s.replace(/,/g, ''));
function quotes(files, re) {
  return files.flatMap(f =>
    read(f)
      .split('\n')
      .flatMap((line, i) =>
        [...line.matchAll(re)].map(m => ({ where: `${f}:${i + 1}`, value: num(m[1]) })),
      ),
  );
}

test('every quoted pipeline-skill count equals the skills on disk', () => {
  const n = fs
    .readdirSync(path.join(ROOT, 'skills'))
    .filter(s => fs.existsSync(path.join(ROOT, 'skills', s, 'scripts', 'skillkit.py'))).length;
  const found = quotes(DOCS, /\b(\d+) (?:pipeline skills|pipeline skill suites|skill suites)\b/g);
  assert.ok(found.length >= 2, 'the count is quoted somewhere');
  assert.deepEqual(
    found.filter(q => q.value !== n).map(q => `${q.where}: ${q.value}, disk ${n}`),
    [],
  );
});

test('every quoted learned-rule budget equals LEARNED_BUDGET', () => {
  const re =
    /(\d{1,2},?\d{3})-character budget|budget,? (?:of )?(?:about )?(\d{1,2},?\d{3}) characters|budget \(about (\d{1,2},?\d{3})\)/g;
  const found = DOCS.flatMap(
    f =>
      read(f)
        .replace(/\n(?!\n)/g, ' ')
        .match(re) || [],
  ).map(s => ({ text: s, value: num(s.match(/\d{1,2},?\d{3}/)[0]) }));
  assert.ok(found.length >= 2, 'the budget is quoted somewhere');
  assert.deepEqual(
    found.filter(q => q.value !== LEARNED_BUDGET).map(q => q.text),
    [],
  );
});

test('rule-file sizes and caps quoted in the docs match the files and the caps test', () => {
  const caps = Object.fromEntries(
    [...read('tests/hooks.test.js').matchAll(/size\('(\w+)\.md'\) <= (\d+)/g)].map(m => [
      m[1],
      Number(m[2]),
    ]),
  );
  assert.deepEqual(Object.keys(caps).sort(), ['core', 'house', 'python', 'r']);
  const found = [...DOCS, 'HANDOFF.md'].flatMap(f =>
    [...read(f).matchAll(/\b(core|house|r|python)\.md (\d+)\/(\d+)/g)].map(m => ({
      f,
      file: m[1],
      size: Number(m[2]),
      cap: Number(m[3]),
    })),
  );
  const bad = found.flatMap(q => {
    const size = read(`rules/${q.file}.md`).length;
    return q.size === size && q.cap === caps[q.file]
      ? []
      : [`${q.f}: ${q.file}.md ${q.size}/${q.cap}, disk ${size}, cap ${caps[q.file]}`];
  });
  assert.deepEqual(bad, []);
});
