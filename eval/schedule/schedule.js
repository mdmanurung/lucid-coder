#!/usr/bin/env node
// Randomized-block schedule for eval runs (WP6 Stage 0). It writes a development or pilot
// manifest only; it refuses to write a confirmation manifest (see eval/CONFIRMATION-SEALING.md).
//
// Usage:
//   node eval/schedule/schedule.js <spec.json>            print the TSV
//   node eval/schedule/schedule.js <spec.json> --write    write <spec>.tsv (or .placeholder.tsv) beside it
//
// Spec: { set: "development"|"pilot", seed, arms: [..], models: [..], replicates,
//         tasks: [{ id, family }], held_out_families: [..] }
// A block is one (task, model, replicate) and runs every arm once. Arm order comes from a
// seeded random Latin square per (task, model): replicate r takes row r mod k, so with
// replicates a multiple of k each arm sits in each position equally often. Block order is
// shuffled within each (replicate, model). Tasks in a held-out family are refused, so the
// development/confirmation split is by family, never by seed. That split is only as good as
// held_out_families: an empty list holds nothing out, and the CLI warns about it.
// A spec with a `placeholders` object is written as <spec>.placeholder.tsv, so the file
// name says its values are not approved.

const fs = require('node:fs');
const crypto = require('node:crypto');

// mulberry32, the generator run.sh and side-by-side.js use.
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function shuffle(xs, rand) {
  const out = [...xs];
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

// Cyclic Latin square with rows, columns and symbols each permuted at random.
function latinSquare(arms, rand) {
  const k = arms.length;
  const rows = shuffle([...Array(k).keys()], rand);
  const cols = shuffle([...Array(k).keys()], rand);
  const symbols = shuffle(arms, rand);
  return rows.map((r) => cols.map((c) => symbols[(r + c) % k]));
}

function schedule(spec) {
  if (spec.set === 'confirmation') {
    throw new Error('confirmation manifests are generated and kept outside every implementer worktree; see eval/CONFIRMATION-SEALING.md');
  }
  if (!['development', 'pilot'].includes(spec.set)) throw new Error('set must be development or pilot');
  if (!Number.isInteger(spec.seed) || spec.seed < 0) throw new Error('seed must be a non-negative integer chosen by the user');
  if (!Array.isArray(spec.arms) || spec.arms.length < 2 || new Set(spec.arms).size !== spec.arms.length) throw new Error('arms: two or more distinct arms');
  if (!Number.isInteger(spec.replicates) || spec.replicates < 1) throw new Error('replicates must be a positive integer');
  const ids = spec.tasks.map((t) => t.id);
  if (new Set(ids).size !== ids.length) throw new Error('duplicate task id');
  const heldOut = new Set(spec.held_out_families || []);
  const leaked = spec.tasks.filter((t) => !t.family || heldOut.has(t.family));
  if (leaked.length) throw new Error(`tasks without a family or in a held-out family: ${leaked.map((t) => t.id).join(', ')}`);

  const rand = rng(spec.seed);
  const squares = {};
  for (const t of spec.tasks) for (const m of spec.models) squares[`${t.id}|${m}`] = latinSquare(spec.arms, rand);
  const rows = [];
  for (let rep = 1; rep <= spec.replicates; rep++) {
    for (const model of spec.models) {
      for (const task of shuffle(spec.tasks, rand)) {
        const order = squares[`${task.id}|${model}`][(rep - 1) % spec.arms.length];
        const block = `${task.id}|${model}|r${rep}`;
        order.forEach((arm, i) => rows.push({ set: spec.set, block, family: task.family, task: task.id, model, replicate: rep, position: i + 1, arm }));
      }
    }
  }
  return rows;
}

// Problems that do not stop a schedule but must be read before trusting it.
function warnings(spec) {
  return [
    ...(spec.held_out_families && spec.held_out_families.length ? [] : ['held_out_families is empty: nothing is held out, so the family split guards nothing']),
    ...(spec.placeholders ? [`placeholder values, not approved: ${Object.keys(spec.placeholders).join(', ')}`] : []),
  ];
}

const tsvPath = (specPath, spec) => specPath.replace(/\.json$/, spec.placeholders ? '.placeholder.tsv' : '.tsv');

const COLUMNS = ['set', 'block', 'family', 'task', 'model', 'replicate', 'position', 'arm'];
const tsv = (rows) => [COLUMNS.join('\t'), ...rows.map((r) => COLUMNS.map((c) => r[c]).join('\t'))].join('\n') + '\n';

if (require.main === module) {
  try {
    const [specPath] = process.argv.slice(2);
    const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
    const out = tsv(schedule(spec));
    for (const w of warnings(spec)) console.error(`schedule.js: warning: ${w}`);
    if (process.argv.includes('--write')) {
      const target = tsvPath(specPath, spec);
      fs.writeFileSync(target, out);
      console.log(`wrote ${target} (sha256 ${crypto.createHash('sha256').update(out).digest('hex')})`);
    } else {
      process.stdout.write(out);
    }
  } catch (err) {
    console.error(`schedule.js: ${err.message}`);
    process.exit(1);
  }
}

module.exports = { schedule, tsv, warnings, tsvPath, latinSquare, rng };
