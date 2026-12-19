// Repo consistency: versions, skill frontmatter and cited paths agree with disk.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const ROOT = path.resolve(__dirname, '..');
const read = p => fs.readFileSync(path.join(ROOT, p), 'utf8');
const exists = p => fs.existsSync(path.join(ROOT, p));

// Every SKILL.md under skills/, at any depth, as a root-relative path.
function skillFiles(dir = 'skills') {
  return fs.readdirSync(path.join(ROOT, dir), { withFileTypes: true }).flatMap(e => {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) return skillFiles(p);
    return e.name === 'SKILL.md' ? [p] : [];
  });
}
const SKILLS = skillFiles();
const SKILL_DIRS = new Set(
  fs
    .readdirSync(path.join(ROOT, 'skills'), { withFileTypes: true })
    .filter(e => e.isDirectory())
    .map(e => e.name),
);

test('package.json version matches plugin.json', () => {
  const pkg = JSON.parse(read('package.json'));
  const plugin = JSON.parse(read('.claude-plugin/plugin.json'));
  assert.equal(pkg.version, plugin.version);
});

test('CITATION.cff and CHANGELOG.md exist and the citation version matches', () => {
  const pkg = JSON.parse(read('package.json'));
  assert.ok(exists('CHANGELOG.md'), 'CHANGELOG.md is missing');
  const cff = read('CITATION.cff').match(/^version:\s*(\S+)\s*$/m);
  assert.ok(cff, 'CITATION.cff has no version line');
  assert.equal(cff[1], pkg.version);
});

test('each SKILL.md has a name equal to its directory and a description', () => {
  for (const file of SKILLS) {
    const fm = read(file).match(/^---\n([\s\S]*?)\n---/);
    assert.ok(fm, `${file}: no frontmatter`);
    const name = fm[1].match(/^name:\s*(.+)$/m);
    assert.equal(name && name[1].trim(), path.basename(path.dirname(file)), `${file}: name`);
    // description: inline text, or a block scalar (>-, |) followed by indented lines
    const desc = fm[1].match(/^description:[ \t]*(.*)\n?((?:[ \t]+.*\n?)*)/m);
    const text = desc ? (desc[1].replace(/^[>|][-+]?$/, '') + desc[2]).trim() : '';
    assert.ok(text.length > 0, `${file}: empty description`);
  }
});

test('every references/ path cited in a SKILL.md exists', () => {
  let crossSkillContracts = 0;
  const missing = SKILLS.flatMap(file => {
    const cited =
      read(file).match(/(?<![\w/.~-])(?:\.\.\/[\w-]+\/)?references\/[\w./-]*[\w-]\.\w+/g) || [];
    crossSkillContracts += cited.filter(
      ref => ref === '../lucid-coder/references/contracts.md',
    ).length;
    return cited
      .filter(ref => !exists(path.join(path.dirname(file), ref)))
      .map(ref => `${file}: ${ref}`);
  });
  assert.ok(
    crossSkillContracts >= 21,
    `expected >= 21 cross-skill contracts.md links, found ${crossSkillContracts}`,
  );
  assert.deepEqual(missing, []);
});

test('every /lucid-coder:<skill> citation resolves to a skill directory', () => {
  const sources = [
    'README.md',
    ...SKILLS,
    ...fs
      .readdirSync(path.join(ROOT, 'rules'))
      .filter(f => f.endsWith('.md'))
      .map(f => `rules/${f}`),
  ];
  const missing = sources.flatMap(file =>
    [...read(file).matchAll(/\/lucid-coder:([a-z0-9-]+)/g)]
      .filter(m => !SKILL_DIRS.has(m[1]))
      .map(m => `${file}: /lucid-coder:${m[1]}`),
  );
  assert.deepEqual(missing, []);
});

test('every markdown path cited in AGENTS.md exists', () => {
  const text = read('AGENTS.md');
  const cited = [
    ...[...text.matchAll(/`([^`\s]+\.md)`/g)].map(m => m[1]),
    ...[...text.matchAll(/\]\(([^)\s#]+\.md)(?:#[^)]*)?\)/g)].map(m => m[1]),
  ].filter(p => !/^[a-z]+:\/\//.test(p));
  assert.deepEqual(
    cited.filter(p => !exists(p)),
    [],
  );
});

test('README.md and site/index.qmd list the same /lucid-coder commands', () => {
  const parseCommands = file => {
    const section =
      read(file)
        .split(/^## Commands\s*$/m)[1]
        ?.split(/^## /m)[0] || '';
    return section
      .split('\n')
      .filter(line => line.startsWith('|') && !/^\|\s*(?:Command|-+)\s*\|/.test(line))
      .map(line => line.split('|')[1].trim());
  };
  const readmeCommands = parseCommands('README.md');
  const siteCommands = parseCommands('site/index.qmd');
  assert.ok(readmeCommands.length > 0, 'README.md Commands table is empty');
  assert.deepEqual(siteCommands, readmeCommands);
});

test('every skill card.yaml validates with contract.js card', () => {
  const cards = [...SKILL_DIRS].sort().filter(s => exists(path.join('skills', s, 'card.yaml')));
  assert.ok(cards.length > 0, 'no skills/*/card.yaml found');
  for (const skill of cards) {
    const r = spawnSync(process.execPath, ['scripts/contract.js', 'card', skill], {
      cwd: ROOT,
      encoding: 'utf8',
    });
    assert.equal(r.status, 0, `${skill}: ${r.stderr || r.stdout}`);
  }
});
