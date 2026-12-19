#!/usr/bin/env node
// Build the rule inventory template from the rule files (WP6 Stage 0, spec 09 v3).
// One row per rule line in rules/*.md: a bullet, a numbered habit, or a paragraph line.
// Headings are skipped. Ids come from file, section and position, so an inserted line
// renumbers its section; the text hash says which exact wording a row describes.
//
// Usage:
//   node eval/craft/rule-inventory.js           print the TSV
//   node eval/craft/rule-inventory.js --write   write eval/craft/RULE_INVENTORY.tsv
//
// Only `class` for rules/house.md is filled ("the user decided these"); every evidence
// column is left empty. Nothing here measures a rule.

const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const ROOT = path.join(__dirname, '..', '..');
const COLUMNS = [
  'rule_id',
  'source',
  'text_sha256',
  'class',
  'context',
  'comparison',
  'primary_metric',
  'status',
  'evidence_link',
  'approval',
  'text',
];
const FILES = ['core.md', 'house.md', 'r.md', 'python.md'];

const slug = s =>
  s
    .toLowerCase()
    .replace(/\(.*?\)/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');

function inventory(root = ROOT) {
  const rows = [];
  for (const file of FILES) {
    const stem = file.replace(/\.md$/, '');
    let section = 'intro';
    let n = 0;
    fs.readFileSync(path.join(root, 'rules', file), 'utf8')
      .split('\n')
      .forEach((line, i) => {
        if (/^#/.test(line)) {
          section = slug(line.replace(/^#+\s*/, '').split(':')[0]);
          n = 0;
          return;
        }
        if (!line.trim()) return;
        n++;
        rows.push({
          rule_id: `${stem}.${section}.${n}`,
          source: `rules/${file}:${i + 1}`,
          text_sha256: crypto.createHash('sha256').update(line).digest('hex'),
          class: file === 'house.md' ? 'approved-house-preference' : '',
          context: '',
          comparison: '',
          primary_metric: '',
          status: '',
          evidence_link: '',
          approval: '',
          text: line.replace(/\t/g, ' ').slice(0, 80),
        });
      });
  }
  return rows;
}

const tsv = rows =>
  [COLUMNS.join('\t'), ...rows.map(r => COLUMNS.map(c => r[c]).join('\t'))].join('\n') + '\n';

if (require.main === module) {
  const out = tsv(inventory());
  if (process.argv.includes('--write'))
    fs.writeFileSync(path.join(__dirname, 'RULE_INVENTORY.tsv'), out);
  else process.stdout.write(out);
}

module.exports = { inventory, tsv, COLUMNS };
