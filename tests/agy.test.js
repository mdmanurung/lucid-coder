// Antigravity staging, hooks.js/agy.js protojson contract, and store isolation.
// Contract sources: agy-customizations/docs/hooks.md and docs/plugins.md.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const ROOT = path.resolve(__dirname, '..');
const { stageAgy } = require('../scripts/stage-agy');
const { readCore, readTiers, renderCore, sha256 } = require('../hooks/lib');

const NUDGE = 'If this is a lasting style correction, offer /lucid-coder:learn once.';

function tmpDir(prefix = 'lucid-agy-') {
  return fs.mkdtempSync(path.join(os.tmpdir(), prefix));
}

function cleanEnv(extra = {}) {
  const env = { ...process.env, ...extra };
  for (const k of [
    'CLAUDE_CONFIG_DIR',
    'CLAUDE_PLUGIN_DATA',
    'PLUGIN_DATA',
    'ANTIGRAVITY_APP_DATA_DIR',
    'LUCID_SUBAGENT_MATCHER',
  ]) {
    if (!Object.hasOwn(extra, k)) delete env[k];
  }
  return env;
}

function runNode(scriptPath, { cwd, env = {}, input = '', args = [] } = {}) {
  return spawnSync(process.execPath, [scriptPath, ...args], {
    cwd,
    env: cleanEnv(env),
    input,
    encoding: 'utf8',
  });
}

function fakeRepo(parent, name, origin = 'git@github.com:lab/atlas.git') {
  const repo = path.join(parent, name);
  fs.mkdirSync(path.join(repo, '.git'), { recursive: true });
  fs.writeFileSync(path.join(repo, '.git', 'config'), `[remote "origin"]\n\turl = ${origin}\n`);
  fs.writeFileSync(path.join(repo, '.git', 'HEAD'), 'ref: refs/heads/main\n');
  return repo;
}

function parseInjected(stdout) {
  const parsed = JSON.parse(stdout);
  assert.deepStrictEqual(Object.keys(parsed), ['injectSteps']);
  assert.strictEqual(parsed.injectSteps.length, 1);
  assert.deepStrictEqual(Object.keys(parsed.injectSteps[0]), ['systemMessage']);
  assert.deepStrictEqual(Object.keys(parsed.injectSteps[0].systemMessage), ['systemMessage']);
  return parsed.injectSteps[0].systemMessage.systemMessage;
}

let cachedStage;
function getStaged() {
  if (!cachedStage) cachedStage = stageAgy(path.join(tmpDir('lucid-agy-stage-'), 'lucid-coder'));
  return cachedStage;
}

test('stageAgy validates target name and existence, and builds a clean Antigravity bundle', () => {
  const base = tmpDir('lucid-stage-err-');
  assert.throws(() => stageAgy(path.join(base, 'wrong-name')), /must be named lucid-coder/);
  const existing = path.join(base, 'lucid-coder');
  fs.mkdirSync(existing);
  assert.throws(() => stageAgy(existing), /already exists/);

  const staged = getStaged();
  const pkg = JSON.parse(fs.readFileSync(path.join(ROOT, 'package.json'), 'utf8'));
  const manifest = JSON.parse(fs.readFileSync(path.join(staged, 'plugin.json'), 'utf8'));
  assert.strictEqual(manifest.name, pkg.name);
  assert.strictEqual(manifest.version, pkg.version);
  assert.strictEqual(manifest.logo, 'assets/logo.svg');
  assert.ok(fs.existsSync(path.join(staged, 'assets', 'logo.svg')));
  assert.deepStrictEqual(manifest.skills, ['./skills']);
  assert.strictEqual(manifest.rules, undefined);

  const hooksCfg = JSON.parse(fs.readFileSync(path.join(staged, 'hooks.json'), 'utf8'));
  assert.deepStrictEqual(Object.keys(hooksCfg), ['lucid-coder']);
  const spec = hooksCfg['lucid-coder'];
  assert.strictEqual(spec.SessionStart.length, 2);
  assert.strictEqual(spec.PreInvocation.length, 1);
  const handlers = [...spec.SessionStart, ...spec.PreInvocation];
  assert.strictEqual(handlers.length, 3);
  for (const h of handlers) {
    assert.strictEqual(h.type, 'command');
    assert.ok(h.timeout >= 30, `${h.command}: timeout ${h.timeout}`);
    assert.doesNotMatch(h.command, /&&|\|\||>/);
    const rel = h.command.match(/\.\/(hooks\/\w+\.js)/)[1];
    assert.ok(fs.existsSync(path.join(staged, rel)), rel);
  }

  assert.strictEqual(fs.existsSync(path.join(staged, 'rules')), false);
  assert.strictEqual(fs.existsSync(path.join(staged, 'AGENTS.md')), false);
  assert.strictEqual(fs.existsSync(path.join(staged, 'hooks', 'hooks.json')), false);

  const ruleFiles = ['core.md', 'house.md', 'r.md', 'python.md'];
  assert.strictEqual(ruleFiles.length, 4);
  for (const f of ruleFiles) {
    assert.strictEqual(
      sha256(fs.readFileSync(path.join(staged, 'hooks', 'rules', f))),
      sha256(fs.readFileSync(path.join(ROOT, 'rules', f))),
      f,
    );
  }

  const expectedSkills = fs
    .readdirSync(path.join(ROOT, 'skills'), { withFileTypes: true })
    .filter(e => e.isDirectory() && fs.existsSync(path.join(ROOT, 'skills', e.name, 'SKILL.md')))
    .map(e => e.name);
  assert.strictEqual(expectedSkills.length, 28);
  for (const s of expectedSkills) {
    assert.ok(fs.existsSync(path.join(staged, 'skills', s, 'SKILL.md')), s);
  }

  const zipBase = tmpDir('lucid-agy-zip-');
  const zipPath = path.join(zipBase, 'lucid-coder-agy.zip');
  stageAgy(path.join(zipBase, 'lucid-coder'), { zipPath });
  assert.throws(
    () => stageAgy(path.join(zipBase, 'dup', 'lucid-coder'), { zipPath }),
    /already exists/,
  );
  const listed = spawnSync('python3', ['-m', 'zipfile', '-l', zipPath], { encoding: 'utf8' });
  assert.strictEqual(listed.status, 0, listed.stderr);
  for (const entry of ['plugin.json', 'hooks.json', 'hooks/agy.js', 'hooks/rules/core.md']) {
    assert.match(
      listed.stdout,
      new RegExp(`^${entry.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s`, 'm'),
      entry,
    );
  }
});

test('staged hooks/agy.js session uses workspacePaths over hook cwd and loads trusted repo files', () => {
  const staged = getStaged();
  const home = tmpDir('lucid-agy-sess-');
  const pluginData = path.join(home, 'plugin_data');
  const repo = fakeRepo(home, 'r-only');
  fs.mkdirSync(path.join(repo, 'scripts'));
  fs.writeFileSync(path.join(repo, 'scripts', '01_fit.R'), 'x <- 1\n');
  fs.writeFileSync(
    path.join(repo, 'lucid-coder.yaml'),
    'version: 1\nenv:\n  manager: system\n  r: /usr/bin/Rscript\n',
  );
  fs.writeFileSync(
    path.join(repo, 'lucid-coder.rules.json'),
    JSON.stringify({
      rules: [
        {
          id: 'r-0009',
          topic: 'user.team',
          scope: { kind: 'global' },
          status: 'active',
          statement: 'TEAM AGY RULE',
          why: 'Team choice.',
          source: 'repo-review',
        },
      ],
    }),
  );

  for (const file of ['lucid-coder.yaml', 'lucid-coder.rules.json']) {
    const shown = runNode(path.join(staged, 'scripts', 'rules.js'), {
      cwd: repo,
      env: { HOME: home, PLUGIN_DATA: pluginData },
      args: ['trust', '--show'],
    });
    assert.strictEqual(shown.status, 0, shown.stderr);
    const re = new RegExp(`(?:--- ${file.replace('.', '\\.')}[\\s\\S]*?)?sha256 ([0-9a-f]{64})`);
    // Match the hash immediately following the file's content.
    const sections = shown.stdout.split(/^--- /m);
    const sec = sections.find(s => s.startsWith(file + '\n'));
    const hash = sec.match(/sha256 ([0-9a-f]{64})/)[1];
    const trusted = runNode(path.join(staged, 'scripts', 'rules.js'), {
      cwd: repo,
      env: { HOME: home, PLUGIN_DATA: pluginData },
      args: ['trust', '--sha256', hash],
    });
    assert.strictEqual(trusted.status, 0, trusted.stderr);
  }

  // Hook cwd is <staged> (which holds both .py and .R files), while workspacePaths points to r-only.
  const sess = runNode(path.join(staged, 'hooks', 'agy.js'), {
    cwd: staged,
    env: { HOME: home, PLUGIN_DATA: pluginData },
    input: JSON.stringify({ workspacePaths: [repo] }),
    args: ['session'],
  });
  assert.strictEqual(sess.status, 0, sess.stderr);
  const text = parseInjected(sess.stdout);
  const expected = renderCore(
    readCore(),
    readTiers(['r']),
    '## Environment (lucid-coder.yaml)\nRun R as /usr/bin/Rscript (system); not the R or Python first on PATH.',
  );
  assert.strictEqual(sha256(text), sha256(expected));
  assert.doesNotMatch(text, /`ruff format` at 88 columns/);

  const learned = runNode(path.join(staged, 'hooks', 'agy.js'), {
    cwd: staged,
    env: { HOME: home, PLUGIN_DATA: pluginData },
    input: JSON.stringify({ workspacePaths: [repo] }),
    args: ['session', 'learned'],
  });
  assert.strictEqual(learned.status, 0, learned.stderr);
  assert.match(parseInjected(learned.stdout), /\[user\.team, repo\] TEAM AGY RULE/);

  // Off mode emits {} cleanly.
  fs.writeFileSync(path.join(pluginData, '.lucid-coder-active'), 'off');
  const offSess = runNode(path.join(staged, 'hooks', 'agy.js'), {
    cwd: staged,
    env: { HOME: home, PLUGIN_DATA: pluginData },
    input: JSON.stringify({ workspacePaths: [repo] }),
    args: ['session'],
  });
  assert.strictEqual(offSess.status, 0);
  assert.strictEqual(offSess.stdout, '{}');
});

test('ANTIGRAVITY_APP_DATA_DIR shares store with PLUGIN_DATA, and CLAUDE_CONFIG_DIR wins when set', () => {
  const staged = getStaged();
  const home = tmpDir('lucid-agy-store-');
  const appData = path.join(home, 'antigravity-cli');
  const pluginData = path.join(appData, 'plugin_data', 'lucid-coder');
  const repo = fakeRepo(home, 'atlas');

  const proposed = runNode(path.join(staged, 'scripts', 'rules.js'), {
    cwd: repo,
    env: { HOME: home, ANTIGRAVITY_APP_DATA_DIR: appData },
    args: [
      'propose',
      '--topic',
      'user.agy_rule',
      '--scope',
      'global',
      '--statement',
      'SHARED RULE',
      '--why',
      'Shared store.',
    ],
  });
  assert.strictEqual(proposed.status, 0, proposed.stderr);
  const id = JSON.parse(proposed.stdout).id;
  const approved = runNode(path.join(staged, 'scripts', 'rules.js'), {
    cwd: repo,
    env: { HOME: home, ANTIGRAVITY_APP_DATA_DIR: appData },
    args: ['approve', id],
  });
  assert.strictEqual(approved.status, 0, approved.stderr);
  assert.ok(fs.existsSync(path.join(pluginData, 'rules.json')));

  const learned = runNode(path.join(staged, 'hooks', 'agy.js'), {
    cwd: staged,
    env: { HOME: home, PLUGIN_DATA: pluginData },
    input: JSON.stringify({ workspacePaths: [repo] }),
    args: ['session', 'learned'],
  });
  assert.strictEqual(learned.status, 0, learned.stderr);
  assert.match(parseInjected(learned.stdout), /SHARED RULE/);

  // Explicit CLAUDE_CONFIG_DIR isolates Claude Code from Antigravity's store.
  const claudeDir = path.join(home, 'claude-isolated');
  const claudeList = runNode(path.join(staged, 'scripts', 'rules.js'), {
    cwd: repo,
    env: { HOME: home, ANTIGRAVITY_APP_DATA_DIR: appData, CLAUDE_CONFIG_DIR: claudeDir },
    args: ['list', '--json'],
  });
  assert.strictEqual(claudeList.status, 0, claudeList.stderr);
  assert.deepStrictEqual(JSON.parse(claudeList.stdout), []);
});

test('staged hooks/agy.js prompt gates on invocationNum, handles commands, and detects Antigravity edit turns', () => {
  const staged = getStaged();
  const home = tmpDir('lucid-agy-prompt-');
  const pluginData = path.join(home, 'plugin_data');
  const repo = fakeRepo(home, 'proj');
  const runPrompt = payload =>
    runNode(path.join(staged, 'hooks', 'agy.js'), {
      cwd: staged,
      env: { HOME: home, PLUGIN_DATA: pluginData },
      input: JSON.stringify({ workspacePaths: [repo], ...payload }),
      args: ['prompt'],
    });

  // invocationNum > 0 is ignored without mutating flags.
  const skipped = runPrompt({
    invocationNum: 1,
    lastUserInput: '<USER_REQUEST>\n/lucid-coder off\n</USER_REQUEST>',
  });
  assert.strictEqual(skipped.status, 0);
  assert.strictEqual(skipped.stdout, '{}');
  assert.strictEqual(fs.existsSync(path.join(pluginData, '.lucid-coder-active')), false);

  // Mode, nudge, lang, and profile commands work at invocationNum: 0 and when omitted.
  const off = runPrompt({
    invocationNum: 0,
    lastUserInput: '<USER_REQUEST>\n/lucid-coder off\n</USER_REQUEST>',
  });
  assert.strictEqual(
    parseInjected(off.stdout),
    'LUCID-CODER OFF (from the next session start or /clear)',
  );
  const on = runPrompt({ lastUserInput: '/lucid-coder on' });
  assert.strictEqual(
    parseInjected(on.stdout),
    'LUCID-CODER ON (from the next session start or /clear)',
  );
  const lang = runPrompt({ invocationNum: 0, lastUserInput: '/lucid-coder lang r' });
  assert.strictEqual(
    parseInjected(lang.stdout),
    'LUCID-CODER LANG R (this repo, from the next session start or /clear)',
  );
  const prof = runPrompt({ invocationNum: 0, lastUserInput: '/lucid-coder profile standard' });
  assert.strictEqual(
    parseInjected(prof.stdout),
    'LUCID-CODER PROFILE STANDARD (this repo, from the next session start or /clear)',
  );
  const nudgeOff = runPrompt({ invocationNum: 0, lastUserInput: '/lucid-coder nudge off' });
  assert.strictEqual(parseInjected(nudgeOff.stdout), 'LUCID-CODER NUDGE OFF');
  const nudgeOn = runPrompt({ invocationNum: 0, lastUserInput: '/lucid-coder nudge on' });
  assert.strictEqual(parseInjected(nudgeOn.stdout), 'LUCID-CODER NUDGE ON');
  const status = runPrompt({ invocationNum: 0, lastUserInput: '/lucid-coder status' });
  assert.strictEqual(
    parseInjected(status.stdout),
    'LUCID-CODER ON · lang: r · profile: standard · nudge: on',
  );

  // Antigravity transcript.jsonl: MODEL edit_file triggers nudge; read-only or planner turns do not.
  const transcript = path.join(home, 'transcript.jsonl');
  const userStep = content => ({ type: 'USER_INPUT', source: 'USER_EXPLICIT', content });
  const modelTools = (...names) => ({
    type: 'MODEL_RESPONSE',
    source: 'MODEL',
    tool_calls: names.map(name => ({ name, args: {} })),
  });
  const plannerExit = () => ({
    type: 'PLANNER_RESPONSE',
    source: 'MODEL',
    tool_calls: [{ name: 'exit_plan_mode', args: {} }],
  });
  const toolResult = () => ({ type: 'GENERIC', source: 'MODEL', content: 'ok' });

  const writeTranscript = entries =>
    fs.writeFileSync(transcript, entries.map(e => JSON.stringify(e)).join('\n') + '\n');

  writeTranscript([
    userStep('<USER_REQUEST>\nfix the script\n</USER_REQUEST>'),
    modelTools('read_file'),
    toolResult(),
    modelTools('edit_file'),
    toolResult(),
  ]);
  const nudged = runPrompt({
    invocationNum: 0,
    lastUserInput: '<USER_REQUEST>\nAlways use |> instead of %>%.\n</USER_REQUEST>',
    transcriptPath: transcript,
  });
  assert.strictEqual(parseInjected(nudged.stdout), NUDGE);

  writeTranscript([
    userStep('<USER_REQUEST>\nexplain this\n</USER_REQUEST>'),
    modelTools('read_file'),
    toolResult(),
  ]);
  const noEdit = runPrompt({
    invocationNum: 0,
    lastUserInput: 'Always use |> instead of %>%.',
    transcriptPath: transcript,
  });
  assert.strictEqual(noEdit.stdout, '{}');

  writeTranscript([
    userStep('<USER_REQUEST>\nfix\n</USER_REQUEST>'),
    modelTools('edit_file'),
    toolResult(),
    userStep('<USER_REQUEST>\nplan next\n</USER_REQUEST>'),
    plannerExit(),
    toolResult(),
  ]);
  const afterPlan = runPrompt({
    invocationNum: 0,
    lastUserInput: 'Always use |> instead of %>%.',
    transcriptPath: transcript,
  });
  assert.strictEqual(afterPlan.stdout, '{}');
});

test('staged hooks/provenance.json passes agy validate --strict and feeds skillkit.provenance()', t => {
  const staged = getStaged();
  const prov = JSON.parse(fs.readFileSync(path.join(staged, 'hooks', 'provenance.json'), 'utf8'));
  const pkg = JSON.parse(fs.readFileSync(path.join(ROOT, 'package.json'), 'utf8'));
  const expectedLockSha = sha256(fs.readFileSync(path.join(ROOT, 'pixi.lock')));
  assert.ok(prov.git_commit && prov.git_commit !== 'unknown', prov.git_commit);
  assert.strictEqual(prov.version, pkg.version);
  assert.strictEqual(prov.pixi_lock_sha256, expectedLockSha);

  // Strip .claude-plugin/ and pixi.lock in a non-git copy so skillkit.provenance() must
  // fall back to hooks/provenance.json for commit, version, and pixi_lock_sha256.
  const copy = path.join(tmpDir('lucid-agy-prov-'), 'lucid-coder');
  fs.cpSync(staged, copy, { recursive: true });
  fs.rmSync(path.join(copy, '.claude-plugin'), { recursive: true, force: true });
  fs.rmSync(path.join(copy, 'plugin.json'), { force: true });
  fs.rmSync(path.join(copy, 'pixi.lock'), { force: true });
  const fakeScript = path.join(copy, 'skills', 'sc-qc', 'scripts', 'sc-qc.py');
  const pixiPy = path.join(ROOT, '.pixi', 'envs', 'dev', 'bin', 'python');
  const pyBin = fs.existsSync(pixiPy) ? pixiPy : 'python3';
  const pyCode = [
    'import sys, types',
    'try: import numpy',
    'except ModuleNotFoundError: sys.modules["numpy"] = types.ModuleType("numpy")',
    'sys.path.insert(0, sys.argv[1])',
    'import skillkit',
    'print("\\n".join(skillkit.provenance(sys.argv[2])))',
  ].join('\n');
  const pyRes = spawnSync(pyBin, ['-c', pyCode, path.join(copy, 'templates'), fakeScript], {
    encoding: 'utf8',
    env: cleanEnv({ PYTHONDONTWRITEBYTECODE: '1' }),
  });
  assert.strictEqual(pyRes.status, 0, pyRes.stderr);
  assert.match(
    pyRes.stdout,
    new RegExp(`^git ${prov.git_commit.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`, 'm'),
  );
  assert.match(
    pyRes.stdout,
    new RegExp(`^lucid-coder ${pkg.version.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`, 'm'),
  );
  assert.match(pyRes.stdout, new RegExp(`^pixi\\.lock sha256 ${expectedLockSha}$`, 'm'));

  const agyBin = path.join(os.homedir(), '.local', 'bin', 'agy');
  const agyCmd = fs.existsSync(agyBin) ? agyBin : 'agy';
  const which = spawnSync(agyCmd, ['--version'], { encoding: 'utf8' });
  if (which.status !== 0) return t.skip('agy CLI not installed');
  const val = spawnSync(agyCmd, ['plugin', 'validate', '--strict', staged], { encoding: 'utf8' });
  assert.strictEqual(val.status, 0, val.stdout + val.stderr);
  assert.match(val.stdout + val.stderr, /Validation passed/);
});
