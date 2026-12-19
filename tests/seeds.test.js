// Seed audit of the 21 pipeline skills: every random call takes the seed, no
// script draws from an unseeded global generator, and each skill that draws
// random numbers has a test that reruns it with the same seed and compares outputs.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '..');
const read = p => fs.readFileSync(path.join(ROOT, p), 'utf8');
const ls = dir => fs.readdirSync(path.join(ROOT, dir));

const PIPELINE = ls('skills').filter(s =>
  fs.existsSync(path.join(ROOT, 'skills', s, 'scripts', 'skillkit.py')),
);
const VENDORED = new Set(['skillkit.py', 'plots.py', 'theme.py', 'palettes.py']);
const own = (skill, ext) =>
  ls(`skills/${skill}/scripts`)
    .filter(f => f.endsWith(ext) && !VENDORED.has(f))
    .map(f => `skills/${skill}/scripts/${f}`);

// Calls that draw random numbers and accept a seed argument.
const SEEDED =
  /\b(sc\.pp\.scrublet|sc\.pp\.pca|sc\.tl\.pca|sc\.pp\.neighbors|sc\.tl\.umap|sc\.tl\.leiden|sc\.tl\.louvain|sc\.tl\.diffmap|sc\.tl\.draw_graph|sc\.pp\.subsample|sc\.tl\.score_genes|sc\.external\.pp\.harmony_integrate|make_nhoods|mu\.prot\.pp\.dsb|NMF|KMeans|PCA|TruncatedSVD|GaussianMixture|default_rng|\w+\.sample)\(/g;
// Draws from numpy's or Python's global generator, which only a global seed fixes.
const GLOBAL_DRAW =
  /\b(np\.random\.(?!default_rng\b|seed\b|Generator\b)\w+|random\.(random|choice|choices|shuffle|sample|randint|uniform|gauss))\(/;

function args(text, open) {
  let depth = 1,
    i = open;
  while (depth && i < text.length) {
    depth += text[i] === '(' ? 1 : text[i] === ')' ? -1 : 0;
    i++;
  }
  return text.slice(open, i - 1);
}

// Each seeded call in a skill script: where it is and whether it takes the seed.
function seededCalls(file) {
  const text = read(file).replace(/#.*$/gm, '');
  return [...text.matchAll(SEEDED)].map(m => {
    const a = args(text, m.index + m[0].length);
    const seeded = m[1] === 'default_rng' ? /\S/.test(a) : /\b(random_state|seed)\s*=/.test(a);
    return { where: `${file}:${text.slice(0, m.index).split('\n').length}`, call: m[1], seeded };
  });
}

test('every random call in a pipeline script takes the seed', () => {
  const calls = PIPELINE.flatMap(s => own(s, '.py')).flatMap(seededCalls);
  assert.ok(calls.length >= 15, `${calls.length} seeded calls found`);
  assert.deepEqual(
    calls.filter(c => !c.seeded).map(c => `${c.where}: ${c.call} without a seed`),
    [],
  );
});

test('no pipeline script draws from an unseeded global generator', () => {
  const bad = PIPELINE.flatMap(s => own(s, '.py')).flatMap(f =>
    read(f)
      .split('\n')
      .map((l, i) => [l.replace(/#.*$/, ''), i + 1])
      .filter(([l]) => GLOBAL_DRAW.test(l))
      .map(([l, n]) => `${f}:${n}: ${l.trim()}`),
  );
  assert.deepEqual(bad, []);
});

test('every pipeline script seeds from --seed, and every R script given a seed sets it', () => {
  const bad = PIPELINE.flatMap(s => [
    ...own(s, '.py').filter(f => !/seed_everything\(p\["seed"\]\)/.test(read(f))),
    ...own(s, '.R').filter(f => /seed/.test(read(f)) && !/set\.seed\(/.test(read(f))),
  ]);
  assert.deepEqual(bad, []);
});

// A test named for a rerun that compares two runs' outputs.
function rerunTests(skill) {
  return ls(`skills/${skill}/tests`)
    .filter(f => f.endsWith('.py'))
    .flatMap(f => {
      const text = read(`skills/${skill}/tests/${f}`);
      return [
        ...text.matchAll(
          /^def (test_\w*(?:rerun|same_seed|reproduces)\w*)\(.*\n((?:(?:[ \t].*)?\n)*)/gm,
        ),
      ]
        .filter(m => /read_bytes\(\)|assert_frame_equal|sha256|filecmp/.test(m[2]))
        .map(m => `${f}::${m[1]}`);
    });
}

test('each pipeline skill that draws random numbers has a same-seed rerun test', () => {
  const missing = PIPELINE.filter(skill => {
    if (rerunTests(skill).length) return false;
    // Deterministic: no seeded call, and a script says so in a comment.
    const scripts = [...own(skill, '.py'), ...own(skill, '.R')];
    const noCalls = own(skill, '.py').every(f => seededCalls(f).length === 0);
    const said = scripts.some(f =>
      /draws? no random numbers|[Nn]either \w+ draws random numbers/.test(read(f)),
    );
    return !(noCalls && said);
  });
  assert.deepEqual(missing, []);
});
