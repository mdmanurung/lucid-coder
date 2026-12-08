const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');

const root = path.join(__dirname, '..');

// The root pixi.toml is the template plus the plugin's own name and the dev feature
// (nodejs, pytest, the test task) with its environment. Anything else must match, so a
// package the skills need (r-mice for longitudinal) cannot sit in one file only.
function withoutDev(text) {
  return text
    .replace(/^name = "lucid-coder"$/m, 'name = "analysis"')
    .replace(/^# dev: [\s\S]*?(?=^\[environments\])/m, '')
    .replace(/^dev = \[.*\]\n/m, '');
}

test('templates/pixi.toml is pixi.toml minus the dev feature', () => {
  const rootToml = fs.readFileSync(path.join(root, 'pixi.toml'), 'utf8');
  const template = fs.readFileSync(path.join(root, 'templates', 'pixi.toml'), 'utf8');
  assert.match(rootToml, /^\[feature\.dev\.dependencies\]$/m);
  assert.strictEqual(withoutDev(rootToml), template);
});

test('templates/pixi.toml has the R packages longitudinal imports', () => {
  const template = fs.readFileSync(path.join(root, 'templates', 'pixi.toml'), 'utf8');
  for (const pkg of ['r-lme4', 'r-lmertest', 'r-reformulas', 'r-mice']) {
    assert.match(template, new RegExp(`^${pkg} = `, 'm'), pkg);
  }
});
