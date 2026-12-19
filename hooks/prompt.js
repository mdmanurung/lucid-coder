// UserPromptSubmit: handle /lucid-coder on|off|status, nudge on|off, lang r|python|both|auto
// and profile off|lightweight|standard|rigorous.
// Other prompts get at most one nudge line. Only the flags are stored;
// prompt text never is (PLAN.md 5.4).
const fs = require('fs');
const path = require('path');
const {
  readMode,
  setMode,
  readLang,
  setLang,
  languages,
  readProfile,
  setProfile,
  stateDir,
  writeOutput,
  readStdin,
} = require('./lib');

const COMMAND = /^[/@$]lucid-coder(?::lucid-coder)?(?:\s+(on|off|status))?$/;
const NUDGE_COMMAND = /^[/@$]lucid-coder(?::lucid-coder)?\s+nudge\s+(on|off)$/;
const LANG_COMMAND = /^[/@$]lucid-coder(?::lucid-coder)?\s+lang\s+(r|python|both|auto)$/;
const PROFILE_COMMAND =
  /^[/@$]lucid-coder(?::lucid-coder)?\s+profile\s+(off|lightweight|standard|rigorous)$/;
const CORRECTION =
  /\b(always|never|don'?t use|do not use|stop using|prefer|instead of|in this lab|from now on)\b/i;
const EDIT_TOOLS = new Set(['Edit', 'Write', 'MultiEdit', 'NotebookEdit']);
const AGY_EDIT_TOOLS = new Set([
  'edit_file',
  'write_file',
  'replace_file_content',
  'multi_replace_file_content',
]);
const TAIL_BYTES = 256 * 1024;
const NUDGE = 'If this is a lasting style correction, offer /lucid-coder:learn once.';

function nudgePath() {
  return path.join(stateDir(), '.lucid-coder-nudge');
}

// Absent flag means on (decision D5).
function nudgeOn() {
  try {
    return fs.readFileSync(nudgePath(), 'utf8').trim() !== 'off';
  } catch (e) {
    return true;
  }
}

function setNudge(arg) {
  if (arg === 'off') {
    fs.mkdirSync(path.dirname(nudgePath()), { recursive: true });
    fs.writeFileSync(nudgePath(), 'off');
    return;
  }
  try {
    fs.unlinkSync(nudgePath());
  } catch (e) {}
}

function readTail(file) {
  const fd = fs.openSync(file, 'r');
  try {
    const size = fs.fstatSync(fd).size;
    const length = Math.min(size, TAIL_BYTES);
    const buf = Buffer.alloc(length);
    fs.readSync(fd, buf, 0, length, size - length);
    return buf.toString('utf8');
  } finally {
    fs.closeSync(fd);
  }
}

// A typed prompt, not a tool result and not injected skill text (isMeta).
function isRealPrompt(entry) {
  if (entry.type === 'USER_INPUT' || entry.source === 'USER_EXPLICIT') {
    return typeof entry.content === 'string' && entry.content.length > 0;
  }
  if (entry.type !== 'user' || entry.isMeta || entry.isSidechain) return false;
  const content = entry.message && entry.message.content;
  if (typeof content === 'string') return true;
  if (!Array.isArray(content)) return false;
  return (
    !content.some(b => b && b.type === 'tool_result') && content.some(b => b && b.type === 'text')
  );
}

function isAssistantEntry(entry) {
  return entry.type === 'assistant' || (entry.source === 'MODEL' && entry.type !== 'GENERIC');
}

function editsTool(entry) {
  if (entry.source === 'MODEL' && Array.isArray(entry.tool_calls)) {
    return entry.tool_calls.some(b => b && AGY_EDIT_TOOLS.has(b.name));
  }
  const content =
    entry.type === 'assistant' && !entry.isSidechain && entry.message && entry.message.content;
  return (
    Array.isArray(content) &&
    content.some(b => b && b.type === 'tool_use' && EDIT_TOOLS.has(b.name))
  );
}

// True if the assistant turn before the current prompt edited code.
// The current prompt may already be in the transcript, so prompts are only a
// boundary once an assistant line has been seen.
function previousTurnEdited(transcriptPath) {
  try {
    const lines = readTail(transcriptPath).split('\n');
    let seenAssistant = false;
    for (let i = lines.length - 1; i >= 0; i--) {
      let entry;
      try {
        entry = JSON.parse(lines[i]);
      } catch (e) {
        continue;
      } // cut first line, blanks
      if (!entry) continue;
      if (isAssistantEntry(entry)) {
        if (editsTool(entry)) return true;
        seenAssistant = true;
        continue;
      }
      if (seenAssistant && isRealPrompt(entry)) return false;
    }
    return false;
  } catch (e) {
    return false;
  }
}

function formatStatus(cwd) {
  const mode = readMode() === 'off' ? 'OFF' : 'ON';
  const lang = readLang(cwd);
  const detected = lang === 'auto' ? languages(cwd) : [];
  const langDetail =
    lang === 'auto' ? `auto (${detected.length ? detected.join(', ') : 'none'})` : lang;
  return `LUCID-CODER ${mode} · lang: ${langDetail} · profile: ${readProfile(cwd)} · nudge: ${nudgeOn() ? 'on' : 'off'}`;
}

function handlePrompt({ prompt: rawPrompt, cwd = process.cwd(), transcriptPath = '' } = {}) {
  try {
    const prompt = String(rawPrompt || '').trim();
    const nudge = prompt.toLowerCase().match(NUDGE_COMMAND);
    if (nudge) {
      setNudge(nudge[1]);
      return nudgeOn() ? 'LUCID-CODER NUDGE ON' : 'LUCID-CODER NUDGE OFF';
    }
    const lang = prompt.toLowerCase().match(LANG_COMMAND);
    if (lang) {
      setLang(lang[1], cwd);
      return `LUCID-CODER LANG ${readLang(cwd).toUpperCase()} (this repo, from the next session start or /clear)`;
    }
    const profile = prompt.toLowerCase().match(PROFILE_COMMAND);
    if (profile) {
      setProfile(profile[1], cwd);
      return `LUCID-CODER PROFILE ${readProfile(cwd).toUpperCase()} (this repo, from the next session start or /clear)`;
    }
    const match = prompt.toLowerCase().match(COMMAND);
    if (match) {
      const arg = match[1] || 'status';
      if (arg !== 'status') {
        try {
          setMode(arg);
        } catch (e) {
          return `LUCID-CODER: could not write the mode flag (${e.code || e.message}); mode unchanged`;
        }
      }
      if (arg === 'status') return formatStatus(cwd);
      // Rules are injected at session start, so a change only lands after /clear or a new session.
      return (
        (readMode() === 'off' ? 'LUCID-CODER OFF' : 'LUCID-CODER ON') +
        ' (from the next session start or /clear)'
      );
    }
    if (
      readMode() !== 'off' &&
      nudgeOn() &&
      CORRECTION.test(prompt) &&
      transcriptPath &&
      previousTurnEdited(transcriptPath)
    ) {
      return NUDGE;
    }
  } catch (e) {
    // fail open: a broken flag write or transcript must not block the prompt
  }
  return '';
}

if (require.main === module) {
  readStdin(payload => {
    const out = handlePrompt({
      prompt: payload.prompt,
      cwd: payload.cwd || process.cwd(),
      transcriptPath: payload.transcript_path,
    });
    if (out) writeOutput('UserPromptSubmit', out);
    process.exit(0);
  });
}

module.exports = { handlePrompt, previousTurnEdited, nudgeOn, setNudge };
