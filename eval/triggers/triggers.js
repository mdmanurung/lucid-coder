#!/usr/bin/env node
// Skill-trigger instrumentation (WP6 Stage 0). Reads stream-json logs from
//   claude -p --output-format stream-json --verbose --include-hook-events
// and counts what the host actually did: Skill tool calls, their tool results and hook
// events. It never reads assistant text or the final `result` string, so a reply that
// claims to have used a skill counts for nothing.
//
// Usage:
//   node eval/triggers/triggers.js extract <log.jsonl>
//   node eval/triggers/triggers.js score <prompts.json> <log-dir>     (log-dir/<id>.jsonl)
//   node eval/triggers/triggers.js commands <prompts.json> --lc DIR [--mx DIR] --out DIR --budget USD
// `commands` only prints shell lines; nothing here starts a model. --budget (USD per run) has
// no default: spend is the user's decision, so it fails without one.
//
// Outcome of one Skill call, from its tool_result (strings from Claude Code 2.1.337):
//   launched            "Launching skill: <name>" (or "Loaded skill instructions" for a forked skill)
//   refused-user-only   "... due to disable-model-invocation ..."
//   unknown             "Unknown skill: <name>" (skill not installed in this session)
//   not-allowed         "... is not in this session's skills allowlist"
//   error               any other is_error result
//   no-result           a tool_use with no tool_result in the log (interrupted or truncated)

const fs = require('node:fs');
const path = require('node:path');

function resultText(content) {
  if (typeof content === 'string') return content;
  if (Array.isArray(content)) return content.map((c) => (typeof c === 'string' ? c : c.text || '')).join('\n');
  return '';
}

function outcomeOf(text, isError) {
  if (/disable-model-invocation/.test(text)) return 'refused-user-only';
  if (/Unknown skill:/.test(text)) return 'unknown';
  if (/not in this session's skills allowlist/.test(text)) return 'not-allowed';
  if (isError) return 'error';
  if (/Launching skill:|Loaded skill instructions/.test(text)) return 'launched';
  return 'error';
}

// One log in, one record out. Malformed lines are counted, not fatal: a truncated
// last line is common when a run is killed.
function extract(text) {
  const calls = new Map();
  const hooks = [];
  const out = { synthetic: false, session_ids: [], skills_available: null, malformed_lines: 0 };
  let order = 0;
  for (const line of text.split('\n')) {
    if (!line.trim()) continue;
    let e;
    try {
      e = JSON.parse(line);
    } catch {
      out.malformed_lines++;
      continue;
    }
    if (e.type === 'synthetic_marker') out.synthetic = true;
    if (e.session_id && !out.session_ids.includes(e.session_id)) out.session_ids.push(e.session_id);
    if (e.type === 'system' && e.subtype === 'init' && Array.isArray(e.skills)) out.skills_available = e.skills;
    if (e.type === 'system' && e.subtype === 'hook_response') {
      hooks.push({
        event: e.hook_event,
        name: e.hook_name,
        outcome: e.outcome,
        exit_code: e.exit_code,
        output_chars: (e.output || '').length,
      });
    }
    const content = e.message && Array.isArray(e.message.content) ? e.message.content : [];
    if (e.type === 'assistant') {
      for (const c of content) {
        if (c.type !== 'tool_use' || c.name !== 'Skill') continue;
        calls.set(c.id, {
          order: order++,
          tool_use_id: c.id,
          skill: (c.input && c.input.skill) || null,
          in_subagent: Boolean(e.parent_tool_use_id),
          outcome: 'no-result',
        });
      }
    }
    if (e.type === 'user') {
      for (const c of content) {
        if (c.type !== 'tool_result' || !calls.has(c.tool_use_id)) continue;
        calls.get(c.tool_use_id).outcome = outcomeOf(resultText(c.content), c.is_error === true);
      }
    }
  }
  out.skill_calls = [...calls.values()].sort((a, b) => a.order - b.order);
  out.hooks = hooks;
  out.launches = {};
  for (const c of out.skill_calls) {
    if (c.outcome === 'launched') out.launches[c.skill] = (out.launches[c.skill] || 0) + 1;
  }
  return out;
}

const rate = (n, d) => (d ? n / d : null);

// Score each manifest prompt against its target skill. `logs` maps prompt id to an
// extract() record, or to nothing when the run is missing (counted as unknown, never TN).
function score(manifest, logs) {
  const rows = manifest.prompts.map((p) => {
    const log = logs[p.id];
    if (!log) return { id: p.id, category: p.category, target: p.target, expect: p.expect, cell: 'unknown' };
    const target = log.skill_calls.filter((c) => c.skill === p.target);
    const launched = target.filter((c) => c.outcome === 'launched');
    const observed = launched.length > 0;
    let cell = 'ambiguous';
    if (p.expect === 'activate') cell = observed ? 'TP' : 'FN';
    if (p.expect === 'none') cell = observed ? 'FP' : 'TN';
    return {
      id: p.id,
      category: p.category,
      target: p.target,
      expect: p.expect,
      cell,
      launched: launched.length,
      launched_in_subagent: launched.filter((c) => c.in_subagent).length,
      repeat_activations: Math.max(0, launched.length - 1),
      refused_user_only: target.filter((c) => c.outcome === 'refused-user-only').length,
      unknown_skill: target.filter((c) => c.outcome === 'unknown').length,
      off_target: Object.keys(log.launches).filter((s) => s !== p.target),
      target_available: log.skills_available ? log.skills_available.includes(p.target) : null,
    };
  });
  const n = (cell) => rows.filter((r) => r.cell === cell).length;
  const [tp, fp, fn, tn] = ['TP', 'FP', 'FN', 'TN'].map(n);
  const ambiguous = rows.filter((r) => r.cell === 'ambiguous');
  return {
    status: 'instrumentation-only',
    tp,
    fp,
    fn,
    tn,
    unknown: n('unknown'),
    // null, never 1, when nothing triggered (precision) or nothing was expected to (recall).
    precision: rate(tp, tp + fp),
    recall: rate(tp, tp + fn),
    ambiguous: { n: ambiguous.length, activated: ambiguous.filter((r) => r.launched > 0).length },
    repeat_activations: rows.reduce((s, r) => s + (r.repeat_activations || 0), 0),
    refused_user_only: rows.reduce((s, r) => s + (r.refused_user_only || 0), 0),
    rows,
  };
}

// Shell-quote one argument for POSIX sh.
const q = (s) => `'${String(s).replace(/'/g, `'\\''`)}'`;

function commands(manifest, { lc, mx, out, budget }) {
  if (!/^\d+(\.\d+)?$/.test(String(budget ?? '')) || Number(budget) <= 0) {
    throw new Error('commands needs --budget USD per run, a positive number the user approved');
  }
  const dirs = { 'lucid-coder': lc, 'mycelium-extra': mx };
  return manifest.prompts.map((p) => {
    const plugins = p.plugins.map((name) => {
      if (!dirs[name]) throw new Error(`prompt ${p.id} needs --${name === 'lucid-coder' ? 'lc' : 'mx'}`);
      return `--plugin-dir ${q(dirs[name])}`;
    });
    // A fresh empty project per prompt, project settings only, no MCP servers, no --safe-mode
    // (safe mode turns plugins off, so it cannot measure triggering).
    return [
      `(cd "$(mktemp -d)" && git init -q && claude -p ${q(p.prompt)}`,
      ...plugins,
      '--setting-sources project --strict-mcp-config',
      `--output-format stream-json --verbose --include-hook-events --max-budget-usd ${budget}`,
      `> ${q(path.join(out, `${p.id}.jsonl`))})`,
    ].join(' ');
  });
}

function main(argv) {
  const [cmd, ...rest] = argv;
  const flag = (name) => {
    const i = rest.indexOf(name);
    return i >= 0 ? rest[i + 1] : undefined;
  };
  if (cmd === 'extract' && rest.length === 1) {
    return JSON.stringify(extract(fs.readFileSync(rest[0], 'utf8')), null, 2);
  }
  if (cmd === 'score' && rest.length === 2) {
    const manifest = JSON.parse(fs.readFileSync(rest[0], 'utf8'));
    const logs = {};
    for (const p of manifest.prompts) {
      const file = path.join(rest[1], `${p.id}.jsonl`);
      if (fs.existsSync(file)) logs[p.id] = extract(fs.readFileSync(file, 'utf8'));
    }
    return JSON.stringify(score(manifest, logs), null, 2);
  }
  if (cmd === 'commands' && rest[0] && flag('--out')) {
    const manifest = JSON.parse(fs.readFileSync(rest[0], 'utf8'));
    const opts = { lc: flag('--lc'), mx: flag('--mx'), out: flag('--out'), budget: flag('--budget') };
    return commands(manifest, opts).join('\n');
  }
  throw new Error('usage: triggers.js extract <log> | score <prompts.json> <log-dir> | commands <prompts.json> --lc DIR [--mx DIR] --out DIR --budget USD');
}

if (require.main === module) {
  try {
    console.log(main(process.argv.slice(2)));
  } catch (err) {
    console.error(`triggers.js: ${err.message}`);
    process.exit(1);
  }
}

module.exports = { extract, score, commands, outcomeOf };
