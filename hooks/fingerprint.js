// Review dedup: one review per exact fingerprint in a session (spec 03,
// "Profiles and triggers"). Pure helpers; no hook calls them yet, because the
// trigger stays a manual /lucid-coder:review until a live trace proves a
// task-boundary hook.
const { sha256 } = require('./lib');

// mode is the review mode; sources maps each source file path to the hash of
// its content. plan, check and context are hashes too. A change to any of them
// gives a new fingerprint; file order does not.
function reviewFingerprint({ mode, sources = {}, plan = '', check = '', context = '' }) {
  if (!mode) throw new Error('reviewFingerprint needs a mode');
  const files = Object.keys(sources)
    .sort()
    .map(file => [file, sources[file]]);
  return sha256(JSON.stringify([mode, files, plan, check, context]));
}

// True when this session has not yet reviewed this fingerprint.
function reviewDue(fingerprint, seen = []) {
  return !Array.from(seen).includes(fingerprint);
}

module.exports = { reviewFingerprint, reviewDue };
