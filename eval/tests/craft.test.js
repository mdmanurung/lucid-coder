// Craft templates: the rule inventory matches the rule files and holds no evidence;
// the instrument templates are well-formed and unfilled.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { inventory, tsv, COLUMNS } = require('../craft/rule-inventory');

const CRAFT = path.join(__dirname, '..', 'craft');
const ROOT = path.join(__dirname, '..', '..');
const readTsv = file => {
  const [head, ...rows] = fs
    .readFileSync(path.join(CRAFT, file), 'utf8')
    .replace(/\n$/, '')
    .split('\n')
    .map(l => l.split('\t'));
  return { head, rows: rows.map(r => Object.fromEntries(head.map((h, i) => [h, r[i]]))) };
};

test('RULE_INVENTORY.tsv is current with rules/*.md', () => {
  assert.strictEqual(
    fs.readFileSync(path.join(CRAFT, 'RULE_INVENTORY.tsv'), 'utf8'),
    tsv(inventory()),
    'rerun: node eval/craft/rule-inventory.js --write',
  );
});

test('each row hashes the exact line it cites; ids are unique; evidence is empty', () => {
  const { head, rows } = readTsv('RULE_INVENTORY.tsv');
  assert.deepStrictEqual(head, COLUMNS);
  assert.strictEqual(new Set(rows.map(r => r.rule_id)).size, rows.length);
  for (const r of rows) {
    const [file, line] = r.source.split(':');
    const text = fs.readFileSync(path.join(ROOT, file), 'utf8').split('\n')[Number(line) - 1];
    assert.strictEqual(
      r.text_sha256,
      crypto.createHash('sha256').update(text).digest('hex'),
      r.rule_id,
    );
    for (const c of ['comparison', 'primary_metric', 'status', 'evidence_link', 'approval'])
      assert.strictEqual(r[c], '', `${r.rule_id} ${c}`);
  }
});

test('instrument templates cover C1-C5 and leave task content blank', () => {
  const { rows } = readTsv('instruments.tsv');
  assert.deepStrictEqual(
    rows.map(r => r.dimension),
    ['C1', 'C2', 'C3', 'C4', 'C5'],
  );
  for (const r of rows)
    for (const c of ['task_id', 'question_text', 'answer_key', 'cap_seconds'])
      assert.strictEqual(r[c], '', `${r.dimension} ${c}`);
  const contrasts = readTsv('style-contrasts.tsv');
  assert.ok(contrasts.rows.every(r => r.variant_a_path === '' && r.variant_b_path === ''));
  assert.strictEqual(readTsv('nochange-cases.tsv').rows.length, 0);
  const protocol = JSON.parse(
    fs.readFileSync(path.join(CRAFT, 'reader-protocol.template.json'), 'utf8'),
  );
  assert.strictEqual(protocol.template, true);
  assert.deepStrictEqual(protocol.arms, []);
});
