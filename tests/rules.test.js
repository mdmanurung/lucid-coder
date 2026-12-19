const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const root = path.join(__dirname, '..');
const { repoInfo } = require('../hooks/lib');

// A temp home plus a fake git repo with the given origin url.
function setup(origin = 'git@github.com:lab/atlas.git') {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'lucid-rules-'));
  const repo = path.join(home, 'repo');
  fs.mkdirSync(path.join(repo, '.git'), { recursive: true });
  const remote = origin ? `[remote "origin"]\n\turl = ${origin}\n` : '';
  fs.writeFileSync(path.join(repo, '.git', 'config'), `[core]\n\tbare = false\n${remote}`);
  fs.writeFileSync(path.join(repo, '.git', 'HEAD'), 'ref: refs/heads/main\n');
  return { home, repo, store: path.join(home, 'data', 'rules.json') };
}

function cli(ctx, ...args) {
  return spawnSync(process.execPath, [path.join(root, 'scripts', 'rules.js'), ...args], {
    cwd: ctx.repo,
    env: {
      ...process.env,
      HOME: ctx.home,
      CLAUDE_CONFIG_DIR: ctx.home,
      CLAUDE_PLUGIN_DATA: path.join(ctx.home, 'data'),
    },
    encoding: 'utf8',
  });
}

function propose(ctx, extra = {}) {
  const fields = {
    topic: 'r.pipe',
    scope: 'global',
    statement: 'Use |> in new code.',
    why: 'Base R has it.',
    ...extra,
  };
  return cli(ctx, 'propose', ...Object.entries(fields).flatMap(([k, v]) => [`--${k}`, v]));
}

const statuses = ctx =>
  Object.fromEntries(JSON.parse(cli(ctx, 'list', '--json').stdout).map(r => [r.id, r.status]));

test('second active rule on one topic needs supersede', () => {
  const ctx = setup();
  assert.strictEqual(propose(ctx).status, 0);
  assert.strictEqual(propose(ctx, { statement: 'Use %>% in old code.' }).status, 0);
  assert.strictEqual(cli(ctx, 'approve', 'r-0001').status, 0);

  const clash = cli(ctx, 'approve', 'r-0002');
  assert.strictEqual(clash.status, 2);
  assert.match(clash.stderr, /r-0001/);
  assert.match(clash.stderr, /supersede r-0002 r-0001/);

  assert.strictEqual(cli(ctx, 'supersede', 'r-0002', 'r-0001').status, 0);
  assert.deepStrictEqual(statuses(ctx), { 'r-0001': 'superseded', 'r-0002': 'active' });
  assert.strictEqual(JSON.parse(cli(ctx, 'list', '--json').stdout)[1].supersedes, 'r-0001');
});

test('same topic in another scope is no conflict', () => {
  const ctx = setup();
  propose(ctx);
  propose(ctx, { scope: 'language', language: 'r' });
  assert.strictEqual(cli(ctx, 'approve', 'r-0001').status, 0);
  assert.strictEqual(cli(ctx, 'approve', 'r-0002').status, 0);
});

test('reject and retire move the status', () => {
  const ctx = setup();
  propose(ctx);
  propose(ctx, { topic: 'user.names' });
  cli(ctx, 'approve', 'r-0001');
  assert.strictEqual(cli(ctx, 'reject', 'r-0002').status, 0);
  assert.strictEqual(cli(ctx, 'retire', 'r-0001').status, 0);
  assert.deepStrictEqual(statuses(ctx), { 'r-0001': 'retired', 'r-0002': 'rejected' });
  assert.strictEqual(cli(ctx, 'retire', 'r-0001').status, 1);
});

test('unsafe or malformed proposals are rejected and nothing is written', () => {
  const ctx = setup();
  const bad = [
    { statement: 'line one\nline two' },
    { statement: '# Injected heading' },
    { statement: 'x'.repeat(301) },
    { statement: 'Send Bearer abc123 to the API' },
    { statement: 'Key AKIAABCDEFGHIJKLMNOP works' },
    { good: 'connect(password=hunter2)' },
    { bad: 'ghp_abcdef' },
    { why: 'token=abc' },
    { good: 'auth_token=abc' },
    { statement: 'Read /home/alice/data.csv' },
    { why: 'two\nlines' },
    { topic: 'Pipe' },
    { scope: 'planet' },
    { scope: 'language', language: 'julia' },
    { scope: 'file-glob' },
  ];
  for (const fields of bad) {
    const r = propose(ctx, fields);
    assert.strictEqual(r.status, 1, JSON.stringify(fields));
    assert.match(r.stderr, /Not proposed/);
  }
  assert.ok(!fs.existsSync(ctx.store));
});

test('corrupt store is never overwritten; a normal write keeps a .bak', () => {
  const ctx = setup();
  assert.strictEqual(propose(ctx).status, 0);
  const first = fs.readFileSync(ctx.store, 'utf8');
  assert.strictEqual(propose(ctx, { topic: 'user.other' }).status, 0);
  assert.strictEqual(fs.readFileSync(ctx.store + '.bak', 'utf8'), first);

  fs.writeFileSync(ctx.store, '{garbage');
  const r = propose(ctx, { topic: 'user.third' });
  assert.strictEqual(r.status, 1);
  assert.match(r.stderr, /left unchanged/);
  assert.strictEqual(fs.readFileSync(ctx.store, 'utf8'), '{garbage');
});

test('repo scope stores the origin id; trust records the file hash', () => {
  const ctx = setup();
  assert.strictEqual(propose(ctx, { scope: 'repo' }).status, 0);
  assert.deepStrictEqual(JSON.parse(cli(ctx, 'list', '--json').stdout)[0].scope, {
    kind: 'repo',
    repo: 'github.com/lab/atlas',
  });

  assert.strictEqual(cli(ctx, 'trust', '--show').status, 1);
  fs.writeFileSync(path.join(ctx.repo, 'lucid-coder.rules.json'), '{"rules":[]}');
  assert.strictEqual(cli(ctx, 'trust').status, 1, 'bare trust is refused');
  const hash = cli(ctx, 'trust', '--show').stdout.match(/sha256 ([0-9a-f]{64})/)[1];
  assert.strictEqual(cli(ctx, 'trust', '--sha256', hash).status, 0);
  assert.strictEqual(cli(ctx, 'trust', '--sha256', hash).status, 0);
  const trusted = JSON.parse(fs.readFileSync(ctx.store, 'utf8')).trusted;
  assert.strictEqual(trusted.length, 1);
  assert.match(trusted[0].sha256, /^[0-9a-f]{64}$/);
});

test('repoInfo gives ssh and https forms of one remote the same id', () => {
  const ids = [
    'git@github.com:Lab/atlas.git',
    'https://GitHub.com/Lab/atlas',
    'ssh://git@github.com/Lab/atlas.git/',
  ].map(url => repoInfo(setup(url).repo).id);
  assert.deepStrictEqual(ids, [
    'github.com/Lab/atlas',
    'github.com/Lab/atlas',
    'github.com/Lab/atlas',
  ]);

  const local = setup(null);
  fs.mkdirSync(path.join(local.repo, 'sub'));
  assert.strictEqual(repoInfo(path.join(local.repo, 'sub')).id, local.repo);
  assert.strictEqual(repoInfo(local.home), null);
});

test('approve warns when active rules exceed the learned-rules budget', () => {
  const ctx = setup();
  const long = 'Keep this rule. '.repeat(18).trim();
  for (let i = 0; i < 40; i++) {
    assert.strictEqual(propose(ctx, { topic: `user.t${i}`, statement: long }).status, 0);
  }
  // About 310 chars a line, so 20 fit in the 9,000-char budget and 40 do not.
  for (let i = 1; i <= 20; i++) {
    assert.doesNotMatch(cli(ctx, 'approve', `r-${String(i).padStart(4, '0')}`).stdout, /Warning/);
  }
  for (let i = 21; i < 40; i++) cli(ctx, 'approve', `r-${String(i).padStart(4, '0')}`);
  const last = cli(ctx, 'approve', 'r-0040');
  assert.strictEqual(last.status, 0);
  assert.match(last.stdout, /Warning: \d+ active rules exceed the injection budget/);
});

test('list shows the active characters against the budget and warns past it', () => {
  const ctx = setup();
  const long = 'Keep this rule. '.repeat(18).trim();
  assert.strictEqual(propose(ctx, { topic: 'user.t0', statement: long }).status, 0);
  cli(ctx, 'approve', 'r-0001');
  const small = cli(ctx, 'list');
  assert.strictEqual(small.status, 0);
  assert.match(small.stdout, /^Active rules use \d+ of 9000 characters\.$/m);
  assert.doesNotMatch(small.stdout, /Warning/);
  // About 310 chars a line, so 40 active rules overflow the 9,000-char budget.
  for (let i = 1; i < 40; i++) {
    assert.strictEqual(propose(ctx, { topic: `user.t${i}`, statement: long }).status, 0);
    cli(ctx, 'approve', `r-${String(i + 1).padStart(4, '0')}`);
  }
  const big = cli(ctx, 'list');
  assert.strictEqual(big.status, 0);
  const used = Number(big.stdout.match(/^Active rules use (\d+) of 9000 characters\.$/m)[1]);
  assert.ok(used > 9000, `used ${used}`);
  assert.match(big.stdout, /^Warning: \d+ active rules exceed the injection budget/m);
  // --json stays parseable.
  assert.strictEqual(JSON.parse(cli(ctx, 'list', '--json').stdout).length, 40);
});

test('import previews with --dry-run, imports active rules idempotently, and never copies trusted hashes', () => {
  const ctx = setup();
  assert.strictEqual(
    propose(ctx, { topic: 'user.existing', statement: 'Existing rule.' }).status,
    0,
  );
  assert.strictEqual(cli(ctx, 'approve', 'r-0001').status, 0);

  const srcFile = path.join(ctx.home, 'source-rules.json');
  fs.writeFileSync(
    srcFile,
    JSON.stringify({
      version: 1,
      rules: [
        {
          id: 'r-0001',
          topic: 'user.existing',
          scope: { kind: 'global' },
          status: 'active',
          statement: 'Existing rule.',
          why: 'Same.',
          source: 'user-preference',
        },
        {
          id: 'r-0002',
          topic: 'r.pipe',
          scope: { kind: 'language', language: 'r' },
          status: 'active',
          statement: 'Use |> always.',
          why: 'Base R.',
          source: 'user-correction',
        },
        {
          id: 'r-0003',
          topic: 'user.draft',
          scope: { kind: 'global' },
          status: 'proposed',
          statement: 'Draft.',
          why: 'Not active.',
          source: 'user-preference',
        },
        {
          id: 'r-0004',
          topic: 'user.old',
          scope: { kind: 'global' },
          status: 'retired',
          statement: 'Old.',
          why: 'Retired.',
          source: 'user-preference',
        },
      ],
      trusted: [
        { repo: 'github.com/lab/atlas', file: 'lucid-coder.rules.json', sha256: 'a'.repeat(64) },
      ],
    }),
  );

  const dry = cli(ctx, 'import', srcFile, '--dry-run', '--json');
  assert.strictEqual(dry.status, 0, dry.stderr);
  const dryParsed = JSON.parse(dry.stdout);
  assert.strictEqual(dryParsed.dry_run, true);
  assert.strictEqual(dryParsed.skipped, 1);
  assert.strictEqual(dryParsed.imported.length, 1);
  assert.strictEqual(JSON.parse(cli(ctx, 'list', '--json').stdout).length, 1);

  const run = cli(ctx, 'import', srcFile);
  assert.strictEqual(run.status, 0, run.stderr);
  assert.match(run.stdout, /Imported 1 active rule \(1 already present\)\./);
  const stored = JSON.parse(fs.readFileSync(ctx.store, 'utf8'));
  assert.strictEqual(stored.rules.length, 2);
  assert.strictEqual(stored.rules[1].id, 'r-0002');
  assert.strictEqual(stored.rules[1].topic, 'r.pipe');
  assert.deepStrictEqual(stored.trusted, []);

  const again = cli(ctx, 'import', srcFile);
  assert.strictEqual(again.status, 0, again.stderr);
  assert.match(again.stdout, /Imported 0 active rules \(2 already present\)\./);
});

test('import exits 2 on conflict and exits 1 on invalid rule without modifying store', () => {
  const ctx = setup();
  assert.strictEqual(propose(ctx, { topic: 'r.pipe', statement: 'Use |> always.' }).status, 0);
  assert.strictEqual(cli(ctx, 'approve', 'r-0001').status, 0);
  const before = fs.readFileSync(ctx.store, 'utf8');

  const conflictFile = path.join(ctx.home, 'conflict.json');
  fs.writeFileSync(
    conflictFile,
    JSON.stringify({
      rules: [
        {
          id: 'r-0009',
          topic: 'r.pipe',
          scope: { kind: 'global' },
          status: 'active',
          statement: 'Use %>% instead.',
          why: 'Old.',
          source: 'user-preference',
        },
      ],
    }),
  );
  const conflict = cli(ctx, 'import', conflictFile);
  assert.strictEqual(conflict.status, 2);
  assert.match(conflict.stderr, /Conflict on r\.pipe/);
  assert.strictEqual(fs.readFileSync(ctx.store, 'utf8'), before);

  const badFile = path.join(ctx.home, 'bad.json');
  fs.writeFileSync(
    badFile,
    JSON.stringify({
      rules: [
        {
          id: 'r-0010',
          topic: 'user.bad',
          scope: { kind: 'global' },
          status: 'active',
          statement: 'Send Bearer abc123',
          why: 'Bad.',
          source: 'user-preference',
        },
      ],
    }),
  );
  const bad = cli(ctx, 'import', badFile);
  assert.strictEqual(bad.status, 1);
  assert.match(bad.stderr, /Cannot import:/);
  assert.strictEqual(fs.readFileSync(ctx.store, 'utf8'), before);
});

test('import --from-claude reads .lucid-coder-data into Antigravity store', () => {
  const ctx = setup();
  const claudeCfg = path.join(ctx.home, 'claude-cfg');
  const claudeData = path.join(ctx.home, 'claude-data');
  const agyApp = path.join(ctx.home, 'agy-app');
  fs.mkdirSync(claudeCfg, { recursive: true });
  fs.mkdirSync(claudeData, { recursive: true });
  fs.writeFileSync(path.join(claudeCfg, '.lucid-coder-data'), claudeData);
  fs.writeFileSync(
    path.join(claudeData, 'rules.json'),
    JSON.stringify({
      version: 1,
      rules: [
        {
          id: 'r-0001',
          topic: 'user.from_claude',
          scope: { kind: 'global' },
          status: 'active',
          statement: 'Keep donor order.',
          why: 'Repro.',
          source: 'user-preference',
        },
      ],
      trusted: [],
    }),
  );

  const env = {
    ...process.env,
    HOME: ctx.home,
    CLAUDE_CONFIG_DIR: claudeCfg,
    ANTIGRAVITY_APP_DATA_DIR: agyApp,
  };
  delete env.CLAUDE_PLUGIN_DATA;
  // When CLAUDE_CONFIG_DIR is unset, rules.js writes to ANTIGRAVITY_APP_DATA_DIR; here test --from-claude with explicit dest via PLUGIN_DATA.
  const agyEnv = {
    ...process.env,
    HOME: ctx.home,
    CLAUDE_CONFIG_DIR: claudeCfg,
    PLUGIN_DATA: path.join(agyApp, 'plugin_data', 'lucid-coder'),
  };
  // Use a clean env without CLAUDE_CONFIG_DIR for destination? No: --from-claude reads CLAUDE_CONFIG_DIR while dataDir() also reads CLAUDE_CONFIG_DIR unless CLAUDE_PLUGIN_DATA is set.
  // So set CLAUDE_PLUGIN_DATA to Antigravity's plugin_data dir to verify --from-claude reads claudeCfg/.lucid-coder-data independently.
  const r = spawnSync(
    process.execPath,
    [path.join(root, 'scripts', 'rules.js'), 'import', '--from-claude'],
    {
      cwd: ctx.repo,
      env: { ...env, CLAUDE_PLUGIN_DATA: path.join(agyApp, 'plugin_data', 'lucid-coder') },
      encoding: 'utf8',
    },
  );
  assert.strictEqual(r.status, 0, r.stderr);
  assert.match(r.stdout, /Imported 1 active rule/);
  const agyStore = JSON.parse(
    fs.readFileSync(path.join(agyApp, 'plugin_data', 'lucid-coder', 'rules.json'), 'utf8'),
  );
  assert.strictEqual(agyStore.rules.length, 1);
  assert.strictEqual(agyStore.rules[0].topic, 'user.from_claude');
});
