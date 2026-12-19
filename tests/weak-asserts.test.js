// Static scan of the skill and eval tests for assertions that can pass on a
// broken script: a bare pytest.raises, a test whose only asserts sit under an
// `if`, `==` on a float literal, a skip inside `except`, a throws with no
// expected error, and assert.ok(true).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '..');
const list = (dir, ext) =>
  fs.existsSync(path.join(ROOT, dir))
    ? fs
        .readdirSync(path.join(ROOT, dir))
        .filter(f => f.endsWith(ext))
        .map(f => `${dir}/${f}`)
    : [];

const PY_TESTS = fs
  .readdirSync(path.join(ROOT, 'skills'))
  .flatMap(s => list(`skills/${s}/tests`, '.py'));
const JS_TESTS = list('eval/tests', '.js');

// Python source as logical lines: brackets and backslashes joined, docstrings
// and comments dropped. Each keeps its first physical line number and indent.
function logicalLines(text) {
  const out = [];
  let buf = null,
    depth = 0,
    inDoc = null;
  text.split('\n').forEach((raw, i) => {
    if (inDoc) {
      if (raw.includes(inDoc)) inDoc = null;
      return;
    }
    const code = raw.replace(/"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'/g, '""').replace(/#.*$/, '');
    if (!buf) {
      const doc = raw.trim().match(/^[rbuf]*("""|''')/);
      if (doc && !raw.trim().slice(doc[0].length).includes(doc[1])) {
        inDoc = doc[1];
        return;
      }
      if (!code.trim()) return;
      buf = { line: i + 1, indent: raw.match(/^ */)[0].length, text: raw.trim() };
    } else buf.text += ' ' + raw.trim();
    for (const ch of code) depth += '([{'.includes(ch) ? 1 : ')]}'.includes(ch) ? -1 : 0;
    if (depth <= 0 && !code.trimEnd().endsWith('\\')) {
      out.push(buf);
      buf = null;
      depth = 0;
    }
  });
  return out;
}

function scanPython(file) {
  const found = [];
  const stack = []; // open blocks: { indent, kind, test }
  const tests = [];
  for (const { line, indent, text } of logicalLines(
    fs.readFileSync(path.join(ROOT, file), 'utf8'),
  )) {
    while (stack.length && stack.at(-1).indent >= indent) stack.pop();
    const where = `${file}:${line}`;
    const kinds = stack.map(s => s.kind);
    if (/^assert\b/.test(text)) {
      const fn = [...stack].reverse().find(s => s.kind === 'def');
      const inner = fn ? kinds.slice(stack.indexOf(fn) + 1) : kinds;
      if (fn && fn.test) (inner.includes('if') ? fn.test.conditional : fn.test.plain).push(where);
      if (
        /[=!]=\s*-?\d+\.\d+(?![\d.])|(?<![\d.])-?\d+\.\d+\s*[=!]=/.test(text) &&
        !/approx|isclose/.test(text)
      ) {
        found.push(`${where}: == on a float literal: ${text}`);
      }
    }
    if (/\bpytest\.skip\(/.test(text) && kinds.includes('except')) {
      found.push(`${where}: pytest.skip inside except: ${text}`);
    }
    for (const m of text.matchAll(/\bpytest\.raises\(([^)]*(?:\([^)]*\)[^)]*)*)\)/g)) {
      if (!/\bmatch\s*=/.test(m[1])) found.push(`${where}: pytest.raises without match=: ${m[0]}`);
    }
    const block = text.match(
      /^(async def|def|class|if|elif|else|for|while|with|try|except|finally)\b.*:$/,
    );
    if (block) {
      const kind = ['elif', 'else'].includes(block[1])
        ? 'if'
        : block[1] === 'async def'
          ? 'def'
          : block[1];
      const entry = { indent, kind };
      if (kind === 'def' && /^(async )?def test_/.test(text)) {
        entry.test = { where, conditional: [], plain: [] };
        tests.push(entry.test);
      }
      stack.push(entry);
    }
  }
  for (const t of tests) {
    if (t.conditional.length && !t.plain.length) {
      found.push(`${t.where}: every assert sits under an if (${t.conditional.join(', ')})`);
    }
  }
  return found;
}

function scanJs(file) {
  return fs
    .readFileSync(path.join(ROOT, file), 'utf8')
    .split('\n')
    .flatMap((text, i) => {
      const where = `${file}:${i + 1}`;
      const out = [];
      // throws(fn) or rejects(fn) with no second argument: any error passes.
      const t = text.match(/assert\.(throws|rejects)\((.*)\);?\s*$/);
      if (t) {
        let depth = 0,
          top = 0;
        for (const ch of t[2]) {
          if ('([{'.includes(ch)) depth++;
          else if (')]}'.includes(ch)) depth--;
          else if (ch === ',' && depth === 0) top++;
        }
        if (top === 0) out.push(`${where}: assert.${t[1]} with no expected error`);
      }
      if (/assert\.ok\(\s*true\b/.test(text)) out.push(`${where}: assert.ok(true)`);
      if (
        /assert\.(strictEqual|equal|deepStrictEqual|deepEqual)\([^,]+,\s*-?\d+\.\d+\s*[,)]/.test(
          text,
        )
      ) {
        out.push(`${where}: equality on a float literal`);
      }
      return out;
    });
}

test('the scan covers the skill and eval tests', () => {
  assert.ok(PY_TESTS.length >= 40, `${PY_TESTS.length} Python test files`);
  assert.ok(JS_TESTS.length >= 5, `${JS_TESTS.length} eval test files`);
});

test('skill and eval tests hold no weak assertion', () => {
  assert.deepEqual([...PY_TESTS.flatMap(scanPython), ...JS_TESTS.flatMap(scanJs)], []);
});
