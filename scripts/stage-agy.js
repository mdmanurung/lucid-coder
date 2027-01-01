#!/usr/bin/env node
// Stage a clean native Antigravity plugin bundle from the repository checkout.
const { spawnSync } = require('child_process');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { parseArgs } = require('util');

const ROOT = path.resolve(__dirname, '..');
const SKIP_DIRS = new Set(['__pycache__', '.pytest_cache', '.ruff_cache', '.pixi', 'node_modules']);

function copyFile(src, dst) {
  fs.mkdirSync(path.dirname(dst), { recursive: true });
  fs.copyFileSync(src, dst);
  fs.chmodSync(dst, fs.statSync(src).mode);
}

function copyTree(srcDir, dstDir, { skipDirs = SKIP_DIRS } = {}) {
  for (const entry of fs.readdirSync(srcDir, { withFileTypes: true })) {
    const src = path.join(srcDir, entry.name);
    const dst = path.join(dstDir, entry.name);
    if (entry.isDirectory()) {
      if (skipDirs.has(entry.name)) continue;
      fs.mkdirSync(dst, { recursive: true });
      copyTree(src, dst, { skipDirs });
    } else if (entry.isFile()) {
      copyFile(src, dst);
    }
  }
}

function writePluginZip(stagedDir, zipPath) {
  const zipOut = path.resolve(zipPath);
  if (fs.existsSync(zipOut)) {
    throw new Error(`target zip already exists: ${zipOut}; pick a new one`);
  }
  fs.mkdirSync(path.dirname(zipOut), { recursive: true });
  const py = [
    'import os, sys, zipfile',
    'out_zip = sys.argv[1]',
    'with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:',
    '    for root, dirs, files in os.walk("."):',
    '        dirs.sort()',
    '        for f in sorted(files):',
    '            full = os.path.join(root, f)',
    '            zf.write(full, os.path.relpath(full, "."))',
  ].join('\n');
  const res = spawnSync('python3', ['-c', py, zipOut], { cwd: stagedDir, encoding: 'utf8' });
  if (res.status !== 0) {
    throw new Error(`zip failed: ${res.stderr || res.stdout || `exit ${res.status}`}`);
  }
  return zipOut;
}

function stageAgy(destDir, { zipPath } = {}) {
  if (!destDir)
    throw new Error('Usage: node scripts/stage-agy.js <target-dir>/lucid-coder [--zip <path.zip>]');
  const out = path.resolve(destDir);
  if (path.basename(out) !== 'lucid-coder') {
    throw new Error(
      'target directory must be named lucid-coder (Antigravity keys plugins and PLUGIN_DATA by folder name)',
    );
  }
  if (fs.existsSync(out)) {
    throw new Error(`target directory already exists: ${out}; pick a new one`);
  }

  const claudeManifest = JSON.parse(
    fs.readFileSync(path.join(ROOT, '.claude-plugin', 'plugin.json'), 'utf8'),
  );

  fs.mkdirSync(out, { recursive: true });

  const agyManifest = {
    name: 'lucid-coder',
    version: claudeManifest.version,
    description: claudeManifest.description,
    author: { name: 'mdmanurung', url: 'https://github.com/mdmanurung' },
    homepage: 'https://mdmanurung.github.io/lucid-coder/',
    repository: 'https://github.com/mdmanurung/lucid-coder',
    logo: 'assets/logo.svg',
    skills: ['./skills'],
  };
  fs.writeFileSync(path.join(out, 'plugin.json'), JSON.stringify(agyManifest, null, 2) + '\n');

  const agyHooks = {
    'lucid-coder': {
      SessionStart: [
        { type: 'command', command: 'node ./hooks/agy.js session', timeout: 30 },
        { type: 'command', command: 'node ./hooks/agy.js session learned', timeout: 30 },
      ],
      PreInvocation: [{ type: 'command', command: 'node ./hooks/agy.js prompt', timeout: 30 }],
    },
  };
  fs.writeFileSync(path.join(out, 'hooks.json'), JSON.stringify(agyHooks, null, 2) + '\n');

  for (const rel of [
    '.claude-plugin/plugin.json',
    'package.json',
    'README.md',
    'LICENSE',
    'CHANGELOG.md',
    'CITATION.cff',
    'assets/logo.svg',
    'pixi.toml',
    'pixi.lock',
  ]) {
    copyFile(path.join(ROOT, rel), path.join(out, rel));
  }

  for (const f of fs.readdirSync(path.join(ROOT, 'hooks'))) {
    if (f.endsWith('.js')) copyFile(path.join(ROOT, 'hooks', f), path.join(out, 'hooks', f));
  }

  const rev = spawnSync('git', ['-C', ROOT, 'rev-parse', '--short', 'HEAD'], { encoding: 'utf8' });
  let gitCommit = rev.status === 0 ? rev.stdout.trim() : 'unknown';
  if (gitCommit !== 'unknown') {
    const dirty = spawnSync('git', ['-C', ROOT, 'status', '--porcelain', '--untracked-files=no'], {
      encoding: 'utf8',
    });
    if (dirty.status === 0 && dirty.stdout.trim()) gitCommit += '+dirty';
  }
  const pixiLockSha256 = crypto
    .createHash('sha256')
    .update(fs.readFileSync(path.join(ROOT, 'pixi.lock')))
    .digest('hex');
  fs.mkdirSync(path.join(out, 'hooks'), { recursive: true });
  fs.writeFileSync(
    path.join(out, 'hooks', 'provenance.json'),
    JSON.stringify(
      { git_commit: gitCommit, version: claudeManifest.version, pixi_lock_sha256: pixiLockSha256 },
      null,
      2,
    ) + '\n',
  );

  for (const f of fs.readdirSync(path.join(ROOT, 'rules'))) {
    if (f.endsWith('.md'))
      copyFile(path.join(ROOT, 'rules', f), path.join(out, 'hooks', 'rules', f));
  }

  for (const f of fs.readdirSync(path.join(ROOT, 'scripts'))) {
    if (f.endsWith('.js')) copyFile(path.join(ROOT, 'scripts', f), path.join(out, 'scripts', f));
  }

  const agentsDir = path.join(ROOT, 'agents');
  if (fs.existsSync(agentsDir)) {
    for (const f of fs.readdirSync(agentsDir)) {
      if (f.endsWith('.md')) copyFile(path.join(agentsDir, f), path.join(out, 'agents', f));
    }
  }

  copyTree(path.join(ROOT, 'templates'), path.join(out, 'templates'));

  const skillSkipDirs = new Set([...SKIP_DIRS, 'tests']);
  for (const entry of fs.readdirSync(path.join(ROOT, 'skills'), { withFileTypes: true })) {
    if (!entry.isDirectory() || SKIP_DIRS.has(entry.name)) continue;
    copyTree(path.join(ROOT, 'skills', entry.name), path.join(out, 'skills', entry.name), {
      skipDirs: skillSkipDirs,
    });
  }

  if (zipPath) writePluginZip(out, zipPath);
  return out;
}

if (require.main === module) {
  try {
    const parsed = parseArgs({
      allowPositionals: true,
      options: { zip: { type: 'string' } },
    });
    const out = stageAgy(parsed.positionals[0], { zipPath: parsed.values.zip });
    console.log(parsed.values.zip ? `${out}\n${path.resolve(parsed.values.zip)}` : out);
  } catch (e) {
    console.error(`ERROR: ${e.message}`);
    process.exit(1);
  }
}

module.exports = { stageAgy, writePluginZip };
