// Antigravity hook entrypoint: SessionStart (`session` / `session learned`) and
// PreInvocation (`prompt`). Emits strict protojson on stdout ({} when silent).
const {
  readMode,
  readCore,
  readActiveRules,
  readTiers,
  languages,
  readEnv,
  readProfile,
  profileBlock,
  renderCore,
  renderLearned,
  rememberDataDir,
  readStdin,
  FALLBACK_CORE,
} = require('./lib');
const { handlePrompt } = require('./prompt');

function writeAgyOutput(text) {
  try {
    if (!text) {
      process.stdout.write('{}');
      return;
    }
    process.stdout.write(
      JSON.stringify({
        injectSteps: [{ systemMessage: { systemMessage: text } }],
      }),
    );
  } catch (e) {
    // stdout closed at hook exit must not surface as a hook failure
  }
}

function workspaceCwd(payload) {
  if (typeof payload.cwd === 'string' && payload.cwd.trim()) return payload.cwd.trim();
  if (
    Array.isArray(payload.workspacePaths) &&
    typeof payload.workspacePaths[0] === 'string' &&
    payload.workspacePaths[0].trim()
  ) {
    return payload.workspacePaths[0].trim();
  }
  return process.cwd();
}

function subagentAllowed(payload) {
  let matcher = null;
  try {
    if (process.env.LUCID_SUBAGENT_MATCHER)
      matcher = new RegExp(process.env.LUCID_SUBAGENT_MATCHER, 'i');
  } catch (e) {
    matcher = null;
  }
  if (!matcher) return true;
  const agentType = String(payload.agentType || payload.agent_type || '').trim();
  return !agentType || matcher.test(agentType);
}

function extractUserPrompt(payload) {
  const raw = String(payload.lastUserInput ?? payload.prompt ?? '');
  const match = raw.match(/<USER_REQUEST>\s*([\s\S]*?)\s*<\/USER_REQUEST>/);
  return (match ? match[1] : raw).trim();
}

function handleSession(payload, learnedPart) {
  if (!subagentAllowed(payload)) return '';
  if (readMode() === 'off') return '';
  const cwd = workspaceCwd(payload);
  if (learnedPart) {
    try {
      const langs = languages(cwd);
      return renderLearned(readActiveRules(langs, cwd));
    } catch (e) {
      return '';
    }
  }
  rememberDataDir();
  let text = '';
  let builtCore = false;
  try {
    const langs = languages(cwd);
    text = renderCore(readCore(), readTiers(langs), readEnv(cwd), profileBlock(readProfile(cwd)));
    builtCore = true;
    const nudge = require('./memory').memoryNudge();
    if (nudge) text += `\n\n${nudge}`;
  } catch (e) {
    if (!builtCore) text = FALLBACK_CORE;
  }
  return text;
}

const mode = process.argv[2];
const learnedPart = process.argv[3] === 'learned';

readStdin(payload => {
  let out = '';
  try {
    if (mode === 'session') {
      out = handleSession(payload, learnedPart);
    } else if (mode === 'prompt') {
      // PreInvocation fires before every model call; gate turn-level commands and nudges on invocationNum === 0.
      if ((payload.invocationNum || 0) === 0) {
        out = handlePrompt({
          prompt: extractUserPrompt(payload),
          cwd: workspaceCwd(payload),
          transcriptPath: payload.transcriptPath || payload.transcript_path || '',
        });
      }
    }
  } catch (e) {
    // fail open
  }
  writeAgyOutput(out);
  process.exit(0);
});
