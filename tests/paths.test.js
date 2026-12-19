// No tracked text file holds a path that exists on one machine only.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const ROOT = path.resolve(__dirname, '..');

// Absolute roots of one machine or one account, and a private synced skill.
// One letter sits in brackets so this file does not match its own patterns.
const MACHINE_PATH = new RegExp(
  [
    String.raw`/export[s]/`,
    String.raw`/hom[e]/[A-Za-z0-9_.-]+/`,
    String.raw`/User[s]/[A-Za-z0-9_.-]+/`,
    String.raw`/tmp/claud[e]-`,
    String.raw`/share/softwar[e]/`,
    String.raw`(?<![\w.])/scratc[h]/`,
    String.raw`~/\.claude/skills/synce[d]`,
    String.raw`[A-Za-z]:\\User[s]\\`,
  ].join('|'),
);

// Each entry: a file or a directory (ending in /), the text it may hold, and why.
const ALLOW = [
  {
    where: 'bench/',
    text: MACHINE_PATH,
    why: 'benchmark projects kept as they ran on the cluster; a record, not docs',
  },
  {
    where: 'eval/task-sources/',
    text: MACHINE_PATH,
    why: 'notes on where each eval task came from, written at the time',
  },
  {
    where: 'eval/tests/gates.test.js',
    text: /\/exports\/archive\/[\w/-]+\/R4_51/,
    why: 'default R env for the gate tests; R_ROOT overrides it, and with no R the tests skip',
  },
  {
    where: 'tests/hooks.test.js',
    text: /\/exports\/archive\/[\w/-]+\/R4_51/,
    why: 'a real-length fixture string, so the 300-character cap on the env block is tested',
  },
  {
    where: 'tests/rules.test.js',
    text: /\/home\/alice\//,
    why: 'a fixture rule statement that names a made-up home path',
  },
  {
    where: 'skills/lucid-coder/references/corpus-examples.md',
    text: /\/home\/workspace\//,
    why: 'quotes a corpus notebook as the example of a bad habit',
  },
  {
    where: 'skills/lucid-coder/references/persona-panel-20261028/corpus-persona.md',
    text: /\/home\/workspace\//,
    why: 'quotes a corpus notebook as the example of a bad habit',
  },
];

const TEXT = /\.(md|qmd|js|json|py|R|r|Rmd|sh|ya?ml|toml|txt|cff|tsv|csv|ipynb|html|css)$/;

function trackedTextFiles() {
  const r = spawnSync('git', ['ls-files', '-z'], { cwd: ROOT, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  return r.stdout.split('\0').filter(f => TEXT.test(f) && fs.existsSync(path.join(ROOT, f)));
}

function hits(file) {
  return fs
    .readFileSync(path.join(ROOT, file), 'utf8')
    .split('\n')
    .flatMap((line, i) => {
      const m = line.match(MACHINE_PATH);
      return m ? [{ file, line: i + 1, text: line, match: m[0] }] : [];
    });
}

const allowed = (h, a) =>
  (a.where.endsWith('/') ? h.file.startsWith(a.where) : h.file === a.where) && a.text.test(h.text);

test('no tracked text file holds a machine path outside the allowlist', () => {
  const found = trackedTextFiles().flatMap(hits);
  const bad = found
    .filter(h => !ALLOW.some(a => allowed(h, a)))
    .map(h => `${h.file}:${h.line}: ${h.match} in "${h.text.trim().slice(0, 100)}"`);
  assert.deepEqual(bad, []);
  // An entry that no longer matches anything is dead weight; drop it.
  const unused = ALLOW.filter(a => !found.some(h => allowed(h, a))).map(a => a.where);
  assert.deepEqual(unused, []);
});

test('every allowlist entry says why', () => {
  for (const a of ALLOW) assert.ok(a.why && a.why.length > 20, a.where);
});
