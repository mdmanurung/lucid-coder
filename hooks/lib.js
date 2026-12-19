// Shared helpers for the lucid-coder hooks. Every reader fails open: a bad
// store or flag never removes the core ruleset.
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');

const RULES_BUDGET = 4000; // learned-rules share when core and rules share one hook (render)
// Learned rules have their own hook output, and Claude Code caps each hook's
// string separately, so they get nearly the whole cap.
const LEARNED_BUDGET = 9000;
const OUTPUT_CAP = 9500; // additionalContext is capped at 10,000 chars
const RULE_MAX = 300;
const SCOPE_ORDER = ['file-glob', 'repo', 'language', 'global']; // narrowest first

const FALLBACK_CORE = [
  '# lucid-coder',
  'Write scientific R/Python for the next reader: one-pass understanding and a clean rerun.',
  'Add a check only if it stops silent data loss, a silent mislabel or a silent overwrite.',
].join('\n');

// Antigravity sets PLUGIN_DATA in hooks and ANTIGRAVITY_APP_DATA_DIR in tool
// shells (where <appDataDir>/plugin_data/lucid-coder is writable in the sandbox).
// Explicit CLAUDE_* variables win so Claude Code and its tests stay isolated.
function agyDataDir() {
  if (process.env.CLAUDE_CONFIG_DIR || process.env.CLAUDE_PLUGIN_DATA) return null;
  if (process.env.PLUGIN_DATA) return process.env.PLUGIN_DATA;
  if (process.env.ANTIGRAVITY_APP_DATA_DIR) {
    return path.join(process.env.ANTIGRAVITY_APP_DATA_DIR, 'plugin_data', 'lucid-coder');
  }
  return null;
}

function stateDir() {
  return process.env.CLAUDE_CONFIG_DIR || agyDataDir() || path.join(os.homedir(), '.claude');
}

function flagPath() {
  return path.join(stateDir(), '.lucid-coder-active');
}

function pointerPath() {
  return path.join(stateDir(), '.lucid-coder-data');
}

// Skills' Bash calls may lack CLAUDE_PLUGIN_DATA, so the hooks leave a pointer
// to the dir the plugin really uses.
function dataDir() {
  if (process.env.CLAUDE_PLUGIN_DATA) return process.env.CLAUDE_PLUGIN_DATA;
  const agy = agyDataDir();
  if (agy) return agy;
  try {
    const pointed = fs.readFileSync(pointerPath(), 'utf8').trim();
    if (pointed) return pointed;
  } catch (e) {}
  return path.join(stateDir(), 'lucid-coder');
}

function rememberDataDir() {
  if (!process.env.CLAUDE_PLUGIN_DATA) return;
  try {
    fs.mkdirSync(stateDir(), { recursive: true });
    fs.writeFileSync(pointerPath(), process.env.CLAUDE_PLUGIN_DATA);
  } catch (e) {}
}

// 'git@host:owner/repo.git' and 'https://host/owner/repo' both become 'host/owner/repo'.
function normaliseRemote(url) {
  const u = url
    .trim()
    .replace(/\/+$/, '')
    .replace(/\.git$/, '');
  const full = u.match(/^[a-z+]+:\/\/(?:[^@/]+@)?([^/:]+)(?::\d+)?\/(.+)$/i);
  if (full) return full[1].toLowerCase() + '/' + full[2];
  const scp = u.match(/^(?:[^@/]+@)?([^/:]+):(.+)$/);
  if (scp) return scp[1].toLowerCase() + '/' + scp[2].replace(/^\/+/, '');
  return u;
}

// The git dir behind <dir>/.git, or null. Like git, a .git without HEAD
// (e.g. a stray empty /tmp/.git) is not a repo.
function gitDirOf(dir) {
  const dotGit = path.join(dir, '.git');
  let gitdir = dotGit;
  try {
    if (fs.statSync(dotGit).isFile()) {
      const m = fs.readFileSync(dotGit, 'utf8').match(/^gitdir:\s*(.+)$/m);
      gitdir = m ? path.resolve(dir, m[1].trim()) : '';
    }
  } catch (e) {
    return null;
  }
  return gitdir && fs.existsSync(path.join(gitdir, 'HEAD')) ? gitdir : null;
}

// Reads .git directly (no git spawn): id is the origin remote, else the root path.
function repoInfo(cwd) {
  for (let dir = path.resolve(cwd); ; dir = path.dirname(dir)) {
    const gitdir = gitDirOf(dir);
    if (gitdir) {
      // Worktrees keep config in the common dir.
      let configDir = gitdir;
      try {
        configDir = path.resolve(
          gitdir,
          fs.readFileSync(path.join(gitdir, 'commondir'), 'utf8').trim(),
        );
      } catch (e) {}
      let id = dir;
      try {
        const config = fs.readFileSync(path.join(configDir, 'config'), 'utf8');
        const section = config.match(/^\s*\[remote\s+"origin"\]([^[]*)/m);
        const url = section && section[1].match(/^\s*url\s*=\s*(.+)$/m);
        if (url) id = normaliseRemote(url[1]);
      } catch (e) {}
      return { root: dir, id };
    }
    if (path.dirname(dir) === dir) return null;
  }
}

// Absent flag means on: lucid-coder is always-on until the user turns it off.
function readMode() {
  try {
    return fs.readFileSync(flagPath(), 'utf8').trim() === 'off' ? 'off' : 'on';
  } catch (e) {
    return 'on';
  }
}

function setMode(mode) {
  if (mode === 'off') {
    fs.mkdirSync(stateDir(), { recursive: true });
    fs.writeFileSync(flagPath(), 'off');
    return;
  }
  try {
    fs.unlinkSync(flagPath());
  } catch (e) {}
}

// Antigravity reserves <plugin_root>/rules/ for frontmatter-triggered static
// rules, so stage-agy.js places the hook tier fragments in hooks/rules/.
function rulesDir() {
  const bundled = path.join(__dirname, 'rules');
  return fs.existsSync(bundled) ? bundled : path.join(__dirname, '..', 'rules');
}

// core.md is the persona (judgement, with its why); house.md is the user-decided
// conventions as flat rules. Both are injected together, before the language tiers.
function readCore() {
  let core;
  try {
    core = fs.readFileSync(path.join(rulesDir(), 'core.md'), 'utf8').trim();
  } catch (e) {
    return FALLBACK_CORE;
  }
  try {
    core += '\n\n' + fs.readFileSync(path.join(rulesDir(), 'house.md'), 'utf8').trim();
  } catch (e) {}
  return core;
}

// Language tiers: rules/<lang>.md, injected after core for the languages
// the repo uses. A missing tier file is just skipped.
function readTiers(langs) {
  const tiers = [];
  for (const lang of langs) {
    try {
      tiers.push(fs.readFileSync(path.join(rulesDir(), `${lang}.md`), 'utf8').trim());
    } catch (e) {}
  }
  return tiers;
}

const SKIP_DIRS = new Set([
  '.git',
  'node_modules',
  'renv',
  '.venv',
  '__pycache__',
  'results',
  'data',
  '.pixi',
  '.snakemake',
  'work',
  '.claude',
  '.agents',
  '.agent',
  '.gemini',
]);
const LANG_EXT = { '.r': 'r', '.rmd': 'r', '.qmd': 'r', '.py': 'python', '.ipynb': 'python' };
const DETECT_DEPTH = 3;
// SessionStart has a 30 s timeout, but a loaded node can spend most of it
// starting, and homes may sit on a network share. So the scan stops after
// SCAN_MS or SCAN_ENTRIES entries and keeps what it found.
const SCAN_MS = 1000;
const SCAN_ENTRIES = 20000;

// Which of r/python the tree under cwd uses, as a Set. Sync scan to depth 3,
// stops once both are found or the budget runs out; never throws.
function detectLanguages(cwd, { budgetMs = SCAN_MS, maxEntries = SCAN_ENTRIES } = {}) {
  const found = new Set();
  const deadline = Date.now() + budgetMs;
  let entries = 0;
  const spent = () => found.size === 2 || ++entries > maxEntries || Date.now() >= deadline;
  const walk = (dir, depth) => {
    if (depth > DETECT_DEPTH) return;
    let handle;
    try {
      handle = fs.opendirSync(dir);
    } catch (e) {
      return;
    }
    try {
      // opendir reads in chunks, so a huge directory is cut off at the cap.
      for (let entry; (entry = handle.readSync()) !== null;) {
        if (spent()) return;
        if (entry.isDirectory()) {
          if (!SKIP_DIRS.has(entry.name)) walk(path.join(dir, entry.name), depth + 1);
          continue;
        }
        const lang = LANG_EXT[path.extname(entry.name).toLowerCase()];
        if (lang) found.add(lang);
      }
    } catch (e) {
      // an fs error leaves what was found so far
    } finally {
      try {
        handle.closeSync();
      } catch (e) {}
    }
  };
  walk(cwd, 0);
  return found;
}

function globToRegExp(glob) {
  if (typeof glob !== 'string' || !glob) return null;
  const g = glob.replace(/\\/g, '/').replace(/^\.\//, '');
  let re = '^';
  for (let i = 0; i < g.length; i++) {
    if (g[i] === '*' && g[i + 1] === '*') {
      if (g[i + 2] === '/') {
        re += '(?:.+/)?';
        i += 2;
      } else {
        re += '.*';
        i += 1;
      }
    } else if (g[i] === '*') {
      re += '[^/]*';
    } else if (g[i] === '?') {
      re += '[^/]';
    } else if ('.\\^$+()[]{}|'.includes(g[i])) {
      re += '\\' + g[i];
    } else {
      re += g[i];
    }
  }
  return new RegExp(re + '$');
}

function scanWorkspaceFiles(cwd, { budgetMs = SCAN_MS, maxEntries = SCAN_ENTRIES } = {}) {
  const files = [];
  const deadline = Date.now() + budgetMs;
  let entries = 0;
  let complete = true;
  const walk = (dir, relDir, depth) => {
    if (depth > DETECT_DEPTH) return;
    let handle;
    try {
      handle = fs.opendirSync(dir);
    } catch (e) {
      complete = false;
      return;
    }
    try {
      for (let entry; (entry = handle.readSync()) !== null;) {
        if (++entries > maxEntries || Date.now() >= deadline) {
          complete = false;
          return;
        }
        const rel = relDir ? `${relDir}/${entry.name}` : entry.name;
        if (entry.isDirectory()) {
          if (!SKIP_DIRS.has(entry.name)) walk(path.join(dir, entry.name), rel, depth + 1);
          if (!complete) return;
          continue;
        }
        files.push(rel);
      }
    } catch (e) {
      complete = false;
    } finally {
      try {
        handle.closeSync();
      } catch (e) {}
    }
  };
  walk(cwd, '', 0);
  return { files, complete };
}

function matchesWorkspace(glob, files) {
  let re;
  try {
    re = globToRegExp(glob);
  } catch (e) {
    return true;
  }
  if (!re) return true;
  const hasSlash = String(glob).replace(/\\/g, '/').replace(/^\.\//, '').includes('/');
  return files.some(f => re.test(hasSlash ? f : path.posix.basename(f)));
}

const LANG_VALUES = { r: ['r'], python: ['python'], both: ['r', 'python'] };

function langPath() {
  return path.join(stateDir(), '.lucid-coder-lang');
}

// The override is per repo: the flag file is a JSON map from repo id (or the
// real path outside a repo) to r, python or both. Anything unreadable, including
// an old plain-text flag, means auto-detect.
function langKey(cwd) {
  let dir = path.resolve(cwd);
  try {
    dir = fs.realpathSync(dir);
  } catch (e) {}
  const repo = repoInfo(dir);
  return repo ? repo.id : dir;
}

function readFlagMap(file) {
  try {
    const map = JSON.parse(fs.readFileSync(file, 'utf8'));
    return map && typeof map === 'object' && !Array.isArray(map) ? map : {};
  } catch (e) {
    return {};
  }
}

function readLangMap() {
  return readFlagMap(langPath());
}

function readLang(cwd = process.cwd()) {
  try {
    const value = readLangMap()[langKey(cwd)];
    return LANG_VALUES[value] ? value : 'auto';
  } catch (e) {
    return 'auto';
  }
}

function setLang(value, cwd = process.cwd()) {
  const map = readLangMap();
  const key = langKey(cwd);
  if (LANG_VALUES[value]) map[key] = value;
  else delete map[key];
  writeAtomic(langPath(), JSON.stringify(map));
}

// Review profile, per repo like lang. Absent or unreadable means off, the
// legacy behaviour. A profile only shapes discretionary review; mandatory
// gates never depend on it.
const PROFILES = {
  lightweight: 'Self-check your own change; review only when asked.',
  standard:
    'After a substantive change, offer one structured review; flag complexity or change-locality problems you saw.',
  rigorous:
    'After a consequential change, offer one independent read-only review; keep extra diagnostics bounded.',
};

function profilePath() {
  return path.join(stateDir(), '.lucid-coder-profile');
}

function readProfile(cwd = process.cwd()) {
  try {
    const value = readFlagMap(profilePath())[langKey(cwd)];
    return Object.hasOwn(PROFILES, value) ? value : 'off';
  } catch (e) {
    return 'off';
  }
}

function setProfile(value, cwd = process.cwd()) {
  const map = readFlagMap(profilePath());
  const key = langKey(cwd);
  if (Object.hasOwn(PROFILES, value)) map[key] = value;
  else delete map[key];
  writeAtomic(profilePath(), JSON.stringify(map));
}

// The profile block for the core part; '' when off, so the default text is unchanged.
function profileBlock(profile) {
  if (!Object.hasOwn(PROFILES, profile)) return '';
  return (
    `## Review profile: ${profile}\n${PROFILES[profile]} ` +
    'Review runs only when the user invokes /lucid-coder:review. ' +
    'Mandatory gates and checks apply in every profile.'
  );
}

// Temp file plus rename, so a crash never leaves a half-written file.
function writeAtomic(file, text) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const tmp = `${file}.${process.pid}.tmp`;
  try {
    fs.writeFileSync(tmp, text);
    fs.renameSync(tmp, file);
  } catch (e) {
    try {
      fs.unlinkSync(tmp);
    } catch (e2) {}
    throw e;
  }
}

// Tier languages for this session: the override flag wins over detection.
function languages(cwd) {
  const lang = readLang(cwd);
  if (lang !== 'auto') return LANG_VALUES[lang];
  return ['r', 'python'].filter(l => detectLanguages(cwd).has(l));
}

const STATUSES = ['proposed', 'active', 'rejected', 'superseded', 'retired'];
const SOURCES = ['user-correction', 'user-preference', 'repo-review'];
const MEMORY_SOURCE = /^user-memory:(?!\.\.?\/)[^\s/]+\/[^\s/]+\.md$/;
const TOPIC = /^[a-z]+(\.[a-z0-9_]+)+$/;
const SECRET =
  /Bearer\s|AKIA[0-9A-Z]{16}|ghp_|sk-[A-Za-z0-9]{20,}|-----BEGIN|(secret|password|token)\s*=/i;
const ABS_PATH = /\/home\/|\/Users\/|\b[A-Za-z]:\\/;

// Returns the first problem with a rule, or null.
function ruleProblem(r) {
  if (!r || typeof r !== 'object') return 'a rule is not an object';
  if (!/^r-\d{4,}$/.test(r.id || '')) return `bad id ${r.id}`;
  if (!TOPIC.test(r.topic || ''))
    return `${r.id}: topic "${r.topic}" must look like r.pipe or user.my_topic`;
  const s = r.scope || {};
  if (s.kind === 'language' && !['r', 'python'].includes(s.language))
    return `${r.id}: language scope needs --language r or python`;
  if (s.kind === 'file-glob' && !s.glob) return `${r.id}: file-glob scope needs --glob`;
  if (s.kind === 'repo' && !s.repo) return `${r.id}: repo scope needs a repo id`;
  if (!['global', 'language', 'repo', 'file-glob'].includes(s.kind))
    return `${r.id}: scope must be global, language, repo or file-glob`;
  if (!r.statement) return `${r.id}: --statement is required`;
  if (!r.why) return `${r.id}: --why is required`;
  for (const field of ['statement', 'why', 'good', 'bad']) {
    const v = r[field];
    if (v == null) continue;
    if (typeof v !== 'string') return `${r.id}: ${field} must be text`;
    if (/[\r\n]/.test(v)) return `${r.id}: ${field} must be one line; remove the newline`;
    if (field !== 'why' && v.length > RULE_MAX)
      return `${r.id}: ${field} is ${v.length} chars; keep it to ${RULE_MAX}`;
    if (SECRET.test(v)) return `${r.id}: ${field} looks like it holds a secret; remove it`;
    if (field !== 'why' && ABS_PATH.test(v))
      return `${r.id}: ${field} holds an absolute path; use a repo-relative path`;
  }
  if (/^\s*#/.test(r.statement) || /^\s*#/.test(r.why))
    return `${r.id}: statement and why cannot start with #`;
  if (!STATUSES.includes(r.status)) return `${r.id}: unknown status ${r.status}`;
  if (!SOURCES.includes(r.source) && !MEMORY_SOURCE.test(r.source || '')) {
    return `${r.id}: source must be one of ${SOURCES.join(', ')} or user-memory:<project>/<file>.md`;
  }
  return null;
}

const RULES_FILE = 'lucid-coder.rules.json';
const UNTRUSTED =
  'lucid-coder.rules.json in this repo is not trusted; run /lucid-coder:rules trust after reviewing it.';

function sha256(buf) {
  return crypto.createHash('sha256').update(buf).digest('hex');
}

function readStore() {
  try {
    return JSON.parse(fs.readFileSync(path.join(dataDir(), 'rules.json'), 'utf8')) || {};
  } catch (e) {
    return {};
  }
}

// True when the store trusts this content of file for this repo id (or, outside
// a repo, this real path). Entries without a file field are for the rules file.
function isTrusted(store, key, file, hash) {
  return (Array.isArray(store.trusted) ? store.trusted : []).some(
    t => t && t.repo === key && (t.file || RULES_FILE) === file && t.sha256 === hash,
  );
}

// Returns the active rules that apply here. A repo file whose hash is not
// trusted sets rules.notice instead of loading, so render can say so.
// langs, when given, drops language-scoped rules for languages not in use.
function readActiveRules(langs, cwd = process.cwd()) {
  const store = readStore();
  let repo = null;
  try {
    repo = repoInfo(cwd);
  } catch (e) {}
  const applies = s =>
    !s ||
    (!(s.kind === 'repo' && !(repo && s.repo === repo.id)) &&
      !(s.kind === 'language' && langs && !langs.includes(s.language)));
  const rules = (Array.isArray(store.rules) ? store.rules : []).filter(
    r => r && r.status === 'active' && applies(r.scope),
  );
  if (rules.some(r => r.scope && r.scope.kind === 'file-glob')) {
    const scan = scanWorkspaceFiles(cwd);
    if (scan.complete && scan.files.length > 0) {
      for (let i = rules.length - 1; i >= 0; i--) {
        const s = rules[i].scope;
        if (s && s.kind === 'file-glob' && !matchesWorkspace(s.glob, scan.files)) {
          rules.splice(i, 1);
        }
      }
    }
  }
  if (!repo) return rules;
  try {
    const text = fs.readFileSync(path.join(repo.root, RULES_FILE));
    if (!isTrusted(store, repo.id, RULES_FILE, sha256(text))) {
      rules.notice = UNTRUSTED;
      return rules;
    }
    // Trusted text can still be malformed; the store's own checks apply to it.
    let skipped = 0;
    for (const r of JSON.parse(text).rules || []) {
      if (ruleProblem(r)) skipped++;
      else if (r.status === 'active') rules.push({ ...r, scope: { kind: 'repo', repo: repo.id } });
    }
    if (skipped)
      rules.notice = `${skipped} rules in lucid-coder.rules.json fail validation and were skipped.`;
  } catch (e) {
    // no repo file, or a broken one: skip it
  }
  return rules;
}

const ENV_FILE = 'lucid-coder.yaml';
const ENV_MAX = 300;
const ENV_UNTRUSTED =
  'lucid-coder.yaml in this repo is not trusted, so its env is not used. ' +
  'Ask which R and Python to use, or run /lucid-coder:rules trust after reviewing it.';
// A path is plain characters, short, normalised, off /proc /dev /sys, and outside the repo
// (a cloned repo can carry any binary) except under <root>/.pixi/envs/.
function envPath(v, root) {
  if (!/^\/[\w.\/+-]+$/.test(v) || v.length > 200 || v !== path.normalize(v)) return false;
  if (/^\/(proc|dev|sys)(\/|$)/.test(v)) return false;
  const roots = [root];
  try {
    roots.push(fs.realpathSync(root));
  } catch (e) {}
  return roots.every(
    r => !(v + '/').startsWith(r + '/') || v.startsWith(path.join(r, '.pixi/envs/')),
  );
}
const ENV_FIELDS = {
  manager: [v => ['pixi', 'conda', 'uv', 'system'].includes(v), 'pixi, conda, uv or system'],
  name: [v => /^[\w.+-]{1,64}$/.test(v), 'a plain env name'],
  prefix: [envPath, 'a plain absolute path'],
  r: [
    (v, root) => envPath(v, root) && ['R', 'Rscript'].includes(path.basename(v)),
    'a plain absolute path to R or Rscript',
  ],
  python: [
    (v, root) => envPath(v, root) && ['python', 'python3'].includes(path.basename(v)),
    'a plain absolute path to python or python3',
  ],
};

// The env named by lucid-coder.yaml at the repo root, as one block of at most
// ENV_MAX chars; '' when there is no file. A bad file gives one warning line.
// A cloned repo can carry the file, so its values reach context only when the
// user trusted this exact content (rules.js trust), as for the rules file.
function readEnv(cwd) {
  let file;
  let buf;
  const repo = repoInfo(cwd);
  const root = repo ? repo.root : path.resolve(cwd);
  try {
    file = path.join(root, ENV_FILE);
    const st = fs.statSync(file); // follows symlinks; a link to /dev/zero is not a file
    if (!st.isFile() || st.size > 8192)
      return `${file} is malformed (not a small file); ignoring it. Ask which R and Python to use.`;
    buf = fs.readFileSync(file);
  } catch (e) {
    return '';
  }
  const text = buf.toString('utf8');
  let env;
  try {
    const doc = require('../scripts/yaml-lite').parse(text);
    if (!doc || doc.version !== 1) throw new Error('version must be 1');
    env = doc.env;
    if (!env || typeof env !== 'object' || Array.isArray(env)) throw new Error('env must be a map');
    if (env.manager == null) throw new Error('env.manager is missing');
    for (const [key, [ok, want]] of Object.entries(ENV_FIELDS)) {
      if (env[key] != null && !(typeof env[key] === 'string' && ok(env[key], root)))
        throw new Error(`env.${key} must be ${want}`);
    }
    for (const k of ['r', 'python']) {
      if (env[k] != null && env.prefix != null && !env[k].startsWith(env.prefix + '/'))
        throw new Error(`env.${k} must be inside env.prefix`);
    }
  } catch (e) {
    // Only the line number or field name, never file text, reaches the context.
    const where = (e.message.match(/^line \d+/) || [e.message])[0];
    return `${file} is malformed (${where}); ignoring it. Ask which R and Python to use.`;
  }
  if (!isTrusted(readStore(), langKey(root), ENV_FILE, sha256(buf))) return ENV_UNTRUSTED;
  const { manager, name, prefix, r, python } = env;
  const runs = [r && `R as ${r}`, python && `Python as ${python}`].filter(Boolean);
  const run = runs.length
    ? `Run ${runs.join(' and ')}`
    : manager === 'pixi' && name
      ? `Run R and Python through \`pixi run -e ${name}\``
      : 'Use this env for R and Python';
  const descs =
    name && prefix
      ? [`${manager} env ${name}, prefix ${prefix}`, `${manager} env ${name}`]
      : [name ? `${manager} env ${name}` : prefix ? `${manager} env at ${prefix}` : manager];
  const head = '## Environment (lucid-coder.yaml)\n';
  const blocks = descs.map(d => `${head}${run} (${d}); not the R or Python first on PATH.`);
  return (
    blocks.find(b => b.length <= ENV_MAX) ||
    `${file} has values too long; ignoring it. Ask which R and Python to use.`
  );
}

// One line, no leading '#', so rule text cannot open a fake heading.
function escapeRule(text) {
  return String(text || '')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^#+\s*/, '')
    .slice(0, RULE_MAX);
}

function scopeRank(rule) {
  const i = SCOPE_ORDER.indexOf(rule.scope && rule.scope.kind);
  return i === -1 ? SCOPE_ORDER.length : i;
}

function scopeLabel(scope) {
  const s = scope || {};
  if (s.kind === 'language') return `language: ${s.language}`;
  if (s.kind === 'file-glob') return `file-glob: ${s.glob}`;
  return s.kind;
}

// The core part: persona, house rules, language tiers, the env block and,
// when a profile is on, its block.
function renderCore(core, tiers = [], env = '', profile = '') {
  let out = 'LUCID-CODER ACTIVE\n\n' + core;
  for (const tier of tiers) out += '\n\n' + tier;
  if (env) out += '\n\n' + env;
  if (profile) out += '\n\n' + profile;
  return out;
}

// The learned part, emitted by its own hook so core text cannot crowd it out.
// '' when there is nothing to say.
function renderLearned(rules) {
  let out = '';
  if (rules.length) out += learnedBlock(0, rules, LEARNED_BUDGET).trimStart();
  if (rules.notice) out += (out ? '\n\n' : '') + rules.notice;
  return out;
}

// Core and rules in one string; the env block sits before the learned rules,
// so their budget counts it.
function render(core, rules, tiers = [], env = '') {
  let out = renderCore(core, tiers, env);
  if (rules.length) out += learnedBlock(out.length, rules);
  if (rules.notice) out += '\n\n' + rules.notice;
  return out;
}

// One line per rule, narrowest scope first, as the hooks inject them.
function learnedLines(rules) {
  return rules
    .slice()
    .sort((a, b) => scopeRank(a) - scopeRank(b))
    .map(
      r =>
        `- [${escapeRule(r.topic)}, ${escapeRule(scopeLabel(r.scope))}] ${escapeRule(r.statement)}`,
    );
}

function learnedBlock(used, rules, cap = RULES_BUDGET) {
  const lines = learnedLines(rules);
  // The 200-char margin also covers the header, the hidden-count line and the trust notice.
  const budget = Math.min(cap, OUTPUT_CAP - used - 200);
  let block = '';
  let shown = 0;
  for (const line of lines) {
    if (block.length + line.length + 1 > budget) break;
    block += line + '\n';
    shown++;
  }
  let out = '\n\n## Learned rules\n' + block;
  if (shown < lines.length) {
    out += `${lines.length - shown} rules not shown; run /lucid-coder:rules.\n`;
  }
  return out;
}

// Native Claude Code: SubagentStart drops raw stdout, so it needs the JSON form.
function writeOutput(event, text) {
  try {
    if (event === 'SubagentStart') {
      process.stdout.write(
        JSON.stringify({ hookSpecificOutput: { hookEventName: event, additionalContext: text } }),
      );
      return;
    }
    process.stdout.write(text);
  } catch (e) {
    // stdout closed at hook exit must not surface as a hook failure
  }
}

// Calls cb once with the parsed payload, or {} on bad input, stdin error or timeout.
function readStdin(cb) {
  let input = '';
  let done = false;
  const finish = () => {
    if (done) return;
    done = true;
    let payload = {};
    try {
      payload = JSON.parse(input.replace(/^﻿/, '')) || {};
    } catch (e) {}
    cb(payload);
  };
  process.stdin.on('data', chunk => {
    input += chunk;
  });
  process.stdin.on('end', finish);
  process.stdin.on('error', finish);
  setTimeout(finish, 1000).unref();
}

module.exports = {
  FALLBACK_CORE,
  readMode,
  setMode,
  readCore,
  readActiveRules,
  readTiers,
  detectLanguages,
  globToRegExp,
  scanWorkspaceFiles,
  readLang,
  setLang,
  languages,
  readProfile,
  setProfile,
  profileBlock,
  escapeRule,
  render,
  renderCore,
  renderLearned,
  learnedLines,
  writeOutput,
  readStdin,
  readEnv,
  dataDir,
  rememberDataDir,
  stateDir,
  agyDataDir,
  repoInfo,
  langKey,
  sha256,
  RULE_MAX,
  RULES_FILE,
  ENV_FILE,
  ruleProblem,
  writeAtomic,
  STATUSES,
  SOURCES,
  LEARNED_BUDGET,
};
