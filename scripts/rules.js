#!/usr/bin/env node
// The one writer of the learned-rules store (PLAN.md 5.2). Exit 0 ok,
// 1 usage or validation error, 2 conflict with an active rule.
const fs = require('fs');
const os = require('os');
const path = require('path');
const { parseArgs } = require('util');
const {
  dataDir,
  repoInfo,
  langKey,
  sha256,
  ruleProblem,
  STATUSES,
  readActiveRules,
  renderLearned,
  learnedLines,
  LEARNED_BUDGET,
  RULES_FILE,
  ENV_FILE,
} = require('../hooks/lib');
const { harvest, markSeen } = require('../hooks/memory');

const USAGE = `Usage: node scripts/rules.js <command>
  list [--status proposed|active|rejected|superseded|retired] [--json]
  propose --topic T --scope global|language|repo|file-glob [--language r|python] [--glob G] [--repo ID]
          --statement S --why W [--good G] [--bad B]
          [--source user-correction|user-preference|repo-review|user-memory:<project>/<file>]
  approve <id>
  supersede <new-id> <old-id>
  reject <id>
  retire <id>
  import [<file> | --from-claude] [--dry-run] [--json]
  trust --show | trust --sha256 <hash>
  harvest [--since-last] [--json] | harvest --mark-seen`;

function die(msg, code = 1) {
  console.error(msg);
  process.exit(code);
}

const today = () => new Date().toISOString().slice(0, 10);
const storePath = () => path.join(dataDir(), 'rules.json');
const scopeKey = s => [s.kind, s.language || s.repo || s.glob || ''].join(':');

function claudeStorePath() {
  const cfg = process.env.CLAUDE_CONFIG_DIR || path.join(os.homedir(), '.claude');
  try {
    const pointed = fs.readFileSync(path.join(cfg, '.lucid-coder-data'), 'utf8').trim();
    if (pointed) return path.join(pointed, 'rules.json');
  } catch (e) {}
  return path.join(cfg, 'lucid-coder', 'rules.json');
}

function scopeText(s) {
  return s.kind === 'global' ? 'global' : `${s.kind}: ${s.language || s.repo || s.glob}`;
}

function load() {
  let text;
  try {
    text = fs.readFileSync(storePath(), 'utf8');
  } catch (e) {
    if (e.code === 'ENOENT') return { version: 1, rules: [], trusted: [] };
    die(`Cannot read ${storePath()}: ${e.message}`);
  }
  let store;
  try {
    store = JSON.parse(text);
  } catch (e) {}
  if (!store || !Array.isArray(store.rules) || !Array.isArray(store.trusted || [])) {
    die(
      `${storePath()} is not a valid store; it was left unchanged. Fix it by hand or restore rules.json.bak.`,
    );
  }
  store.trusted = store.trusted || [];
  return store;
}

function save(store) {
  for (const r of store.rules) {
    const problem = ruleProblem(r);
    if (problem) die(`Not saved: ${problem}`);
  }
  const seen = new Set();
  for (const r of store.rules.filter(x => x.status === 'active')) {
    const key = r.topic + '|' + scopeKey(r.scope);
    if (seen.has(key)) die(`Not saved: two active rules for ${r.topic} (${scopeText(r.scope)})`);
    seen.add(key);
  }
  const file = storePath();
  fs.mkdirSync(path.dirname(file), { recursive: true });
  if (fs.existsSync(file)) fs.copyFileSync(file, file + '.bak');
  const tmp = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(store, null, 2) + '\n');
  fs.renameSync(tmp, file);
}

function find(store, id, status) {
  const r = store.rules.find(x => x.id === id);
  if (!r) die(`No rule ${id}; run: node scripts/rules.js list`);
  if (status && r.status !== status) die(`${id} is ${r.status}, not ${status}`);
  return r;
}

function show(r) {
  return `${r.id} [${r.status}] ${r.topic} (${scopeText(r.scope)}): ${r.statement}`;
}

// The learned-rules hook has a fixed budget; say when active rules fall outside it.
// Counted with every language in use, the most rules a session here can get.
function hiddenWarning() {
  const hidden = (renderLearned(readActiveRules()).match(/(\d+) rules not shown/) || [])[1];
  if (hidden) {
    console.log(
      `Warning: ${hidden} active rules exceed the injection budget and will not reach the model. ` +
        'Retire or narrow some (node scripts/rules.js list --status active).',
    );
  }
}

function currentRepo() {
  const repo = repoInfo(process.cwd());
  if (!repo) die('Not inside a git repository; run this from the repo the rule is for.');
  return repo;
}

const commands = {
  list(store, args, opts) {
    if (opts.status && !STATUSES.includes(opts.status))
      die(`--status must be one of ${STATUSES.join(', ')}`);
    const rules = store.rules.filter(r => !opts.status || r.status === opts.status);
    if (opts.json) return console.log(JSON.stringify(rules, null, 2));
    console.log(rules.length ? rules.map(show).join('\n') : 'No rules.');
    // The same count the learned-rules hook spends, every language included.
    const used = learnedLines(readActiveRules()).reduce((n, line) => n + line.length + 1, 0);
    console.log(`Active rules use ${used} of ${LEARNED_BUDGET} characters.`);
    hiddenWarning();
  },

  propose(store, args, opts) {
    const scope = { kind: opts.scope };
    if (opts.scope === 'language') scope.language = opts.language;
    if (opts.scope === 'file-glob') scope.glob = opts.glob;
    if (opts.scope === 'repo') scope.repo = opts.repo || currentRepo().id;
    const last = Math.max(0, ...store.rules.map(r => parseInt(String(r.id).slice(2), 10) || 0));
    const rule = {
      id: 'r-' + String(last + 1).padStart(4, '0'),
      topic: opts.topic,
      scope,
      statement: opts.statement,
      why: opts.why,
      good: opts.good || null,
      bad: opts.bad || null,
      status: 'proposed',
      supersedes: null,
      source: opts.source || 'user-correction',
      created: today(),
      approved: null,
    };
    const problem = ruleProblem(rule);
    if (problem) die(`Not proposed: ${problem.replace(rule.id + ': ', '')}`);
    store.rules.push(rule);
    save(store);
    console.log(JSON.stringify(rule, null, 2));
  },

  approve(store, [id]) {
    const rule = find(store, id, 'proposed');
    const clash = store.rules.find(
      r =>
        r.status === 'active' &&
        r.topic === rule.topic &&
        scopeKey(r.scope) === scopeKey(rule.scope),
    );
    if (clash) {
      die(
        `${clash.id} is already active for ${rule.topic} (${scopeText(rule.scope)}). ` +
          `To replace it run: node scripts/rules.js supersede ${id} ${clash.id}`,
        2,
      );
    }
    Object.assign(rule, { status: 'active', approved: today() });
    save(store);
    console.log('Approved ' + show(rule));
    hiddenWarning();
  },

  supersede(store, [newId, oldId]) {
    const next = find(store, newId, 'proposed');
    const old = find(store, oldId, 'active');
    if (next.topic !== old.topic || scopeKey(next.scope) !== scopeKey(old.scope)) {
      die(`${newId} and ${oldId} differ in topic or scope; supersede needs both to match`);
    }
    Object.assign(next, { status: 'active', approved: today(), supersedes: oldId });
    old.status = 'superseded';
    save(store);
    console.log(`Approved ${show(next)}\nSuperseded ${oldId}`);
    hiddenWarning();
  },

  reject(store, [id]) {
    find(store, id, 'proposed').status = 'rejected';
    save(store);
    console.log('Rejected ' + id);
  },

  retire(store, [id]) {
    find(store, id, 'active').status = 'retired';
    save(store);
    console.log('Retired ' + id);
  },

  import(store, args, opts) {
    const fromClaude = Boolean(opts['from-claude']);
    if ((fromClaude && args.length !== 0) || (!fromClaude && args.length !== 1)) die(USAGE);
    const srcFile = fromClaude ? claudeStorePath() : path.resolve(args[0]);
    let srcText;
    try {
      srcText = fs.readFileSync(srcFile, 'utf8');
    } catch (e) {
      die(`Cannot read ${srcFile}: ${e.message}`);
    }
    let src;
    try {
      src = JSON.parse(srcText);
    } catch (e) {}
    if (!src || !Array.isArray(src.rules)) {
      die(`${srcFile} is not a valid rules store.`);
    }

    const incoming = src.rules.filter(r => r && r.status === 'active');
    const srcKeys = new Set();
    for (const r of incoming) {
      const problem = ruleProblem(r);
      if (problem) die(`Cannot import: ${problem}`);
      const key = r.topic + '|' + scopeKey(r.scope);
      if (srcKeys.has(key))
        die(`Cannot import: two active rules in ${srcFile} for ${r.topic} (${scopeText(r.scope)})`);
      srcKeys.add(key);
    }

    const activeByKey = new Map(
      store.rules
        .filter(r => r && r.status === 'active')
        .map(r => [r.topic + '|' + scopeKey(r.scope), r]),
    );
    let last = Math.max(0, ...store.rules.map(r => parseInt(String(r.id).slice(2), 10) || 0));
    const imported = [];
    let skipped = 0;

    for (const r of incoming) {
      const existing = activeByKey.get(r.topic + '|' + scopeKey(r.scope));
      if (existing) {
        if (existing.statement === r.statement) {
          skipped++;
          continue;
        }
        die(
          `Conflict on ${r.topic} (${scopeText(r.scope)}): active ${existing.id} says "${existing.statement}", incoming says "${r.statement}"`,
          2,
        );
      }
      imported.push({
        id: 'r-' + String(++last).padStart(4, '0'),
        topic: r.topic,
        scope: r.scope,
        statement: r.statement,
        why: r.why,
        good: r.good || null,
        bad: r.bad || null,
        status: 'active',
        supersedes: null,
        source: r.source,
        created: r.created || today(),
        approved: r.approved || today(),
      });
    }

    if (!opts['dry-run'] && imported.length) {
      store.rules.push(...imported);
      save(store);
    }

    if (opts.json) {
      return console.log(
        JSON.stringify({ dry_run: Boolean(opts['dry-run']), imported, skipped }, null, 2),
      );
    }
    const label = n => `active ${n === 1 ? 'rule' : 'rules'}`;
    const verb = opts['dry-run'] ? 'Would import' : 'Imported';
    console.log(
      `${verb} ${imported.length} ${label(imported.length)} (${skipped} already present).`,
    );
    for (const r of imported) console.log(show(r));
    if (!opts['dry-run']) hiddenWarning();
  },

  // Covers the team rules file and lucid-coder.yaml (the env the hook names).
  // --show prints each file present and its hash from one read; --sha256 trusts
  // only the file with that content, so an edit between review and trust is refused.
  // Outside a git repo only lucid-coder.yaml counts, keyed by the real path.
  trust(store, args, opts) {
    const repo = repoInfo(process.cwd());
    const root = repo ? repo.root : process.cwd();
    const files = (repo ? [RULES_FILE, ENV_FILE] : [ENV_FILE])
      .filter(name => fs.existsSync(path.join(root, name)))
      .map(name => {
        const text = fs.readFileSync(path.join(root, name));
        return { name, text, hash: sha256(text) };
      });
    if (!files.length) die(`No ${repo ? `${RULES_FILE} or ` : ''}${ENV_FILE} at ${root}.`);
    if (opts.show) {
      const head = f => (files.length > 1 ? `--- ${f.name}\n` : '');
      return console.log(
        files
          .map(f => `${head(f)}${f.text.toString('utf8').trimEnd()}\nsha256 ${f.hash}`)
          .join('\n'),
      );
    }
    if (opts.sha256 == null)
      die(`trust needs --sha256 <hash>; run trust --show first and review the file.`);
    const file = files.find(f => f.hash === opts.sha256.toLowerCase());
    if (!file) {
      const now = files.map(f => `${f.name} now has sha256 ${f.hash}`).join('; ');
      die(`Not trusted: ${now}, not the reviewed ${opts.sha256}. Review it again.`);
    }
    // The rules file keeps the hook's repo id; the yaml uses the same key as readEnv.
    const key = file.name === RULES_FILE ? repo.id : langKey(root);
    store.trusted = store.trusted.filter(
      t => !(t.repo === key && (t.file || RULES_FILE) === file.name),
    );
    store.trusted.push({
      repo: key,
      ...(file.name === RULES_FILE ? {} : { file: file.name }),
      sha256: file.hash,
      trusted: today(),
    });
    save(store);
    console.log(
      `Trusted ${file.name} for ${key} (sha256 ${file.hash}). Any edit to it needs trust again.`,
    );
  },
};

// Reads Claude Code memory, never writes it; --mark-seen writes only hashes and a time.
function harvestCommand(opts) {
  if (opts['mark-seen']) return console.log(`Marked ${markSeen()} feedback memories as seen.`);
  const found = harvest({ sinceLast: opts['since-last'] });
  if (opts.json) return console.log(JSON.stringify(found, null, 2));
  if (!found.length) return console.log('No feedback memories to review.');
  for (const c of found) {
    console.log(
      `${c.source} [${c.projects_seen.length > 1 ? 'global' : c.repo || 'no repo'}] ${c.description}`,
    );
  }
}

function main() {
  let parsed;
  try {
    parsed = parseArgs({
      allowPositionals: true,
      options: Object.fromEntries(
        [
          'status',
          'topic',
          'scope',
          'language',
          'glob',
          'repo',
          'statement',
          'why',
          'good',
          'bad',
          'source',
          'sha256',
        ]
          .map(k => [k, { type: 'string' }])
          .concat(
            ['json', 'since-last', 'mark-seen', 'show', 'dry-run', 'from-claude'].map(k => [
              k,
              { type: 'boolean' },
            ]),
          ),
      ),
    });
  } catch (e) {
    die(`${e.message}\n${USAGE}`);
  }
  const [command, ...args] = parsed.positionals;
  if (command === 'harvest') return harvestCommand(parsed.values);
  if (!commands[command]) die(USAGE);
  if (command === 'import') {
    if (args.length > 1) die(USAGE);
  } else {
    const needs = { approve: 1, reject: 1, retire: 1, supersede: 2 }[command] || 0;
    if (args.length !== needs) die(USAGE);
  }
  commands[command](load(), args, parsed.values);
}

main();
