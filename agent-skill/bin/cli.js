#!/usr/bin/env node
// Installs the figma-compose-tdd agent skill into the skills folder of one or more AI coding agents.
// No dependencies: Node >= 18.
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');

const PKG = require('../package.json');
const SKILL_NAME = 'figma-compose-tdd';
const SKILL_SRC = path.join(__dirname, '..', 'skill', SKILL_NAME);
// Copilot custom instructions that guard the locked tests in every chat, not only when the skill runs.
const COPILOT_INSTRUCTIONS = path.join(__dirname, '..', 'copilot', `${SKILL_NAME}-locked-tests.instructions.md`);
const INSTRUCTIONS_DEST = path.join('.github', 'instructions', `${SKILL_NAME}-locked-tests.instructions.md`);

// Where each agent looks for skills: [project folder, user (global) folder].
const AGENTS = {
  copilot: { label: 'GitHub Copilot (VS Code, Visual Studio, Copilot CLI, cloud agent)', project: '.github/skills', global: '~/.copilot/skills', marker: '.github' },
  claude: { label: 'Claude Code', project: '.claude/skills', global: '~/.claude/skills', marker: '.claude' },
  agents: { label: 'Open Agent Skills folder (Codex, Cursor, Copilot, Gemini CLI, OpenCode, Amp, ...)', project: '.agents/skills', global: '~/.agents/skills', marker: '.agents' },
  codex: { label: 'OpenAI Codex', project: '.codex/skills', global: '~/.codex/skills', marker: '.codex' },
  cursor: { label: 'Cursor', project: '.cursor/skills', global: '~/.cursor/skills', marker: '.cursor' },
  windsurf: { label: 'Windsurf', project: '.windsurf/skills', global: '~/.codeium/windsurf/skills', marker: '.windsurf' },
  gemini: { label: 'Gemini CLI', project: '.gemini/skills', global: '~/.gemini/skills', marker: '.gemini' },
};

const HELP = `${SKILL_NAME} ${PKG.version}
Agent skill: Figma -> UX spec -> Compose tests (locked) -> implement -> Robot Framework run -> UI diff -> report.

Usage
  npx ${SKILL_NAME} install   [options]   copy the skill into the agents' skills folders
  npx ${SKILL_NAME} uninstall [options]   remove it again
  npx ${SKILL_NAME} list      [options]   show the agents, folders and what is installed
  npx ${SKILL_NAME} path                  print the folder of the bundled skill

Options
  -a, --agent <name>   ${Object.keys(AGENTS).join(' | ')} | all  (repeatable or comma-separated)
                       default: copilot (.github/skills). Copilot also reads .claude/skills and
                       .agents/skills, so install only one of those for Copilot to avoid duplicates
  -g, --global         install for the current user instead of the project
  -p, --project <dir>  project root (default: current folder)
  -d, --dir <dir>      install into this skills folder instead (any other tool); the skill goes to <dir>/${SKILL_NAME}
  -f, --force          replace an existing copy
  -h, --help           this help
  -v, --version        print the version

Examples
  npx ${SKILL_NAME} install                       # this repo, GitHub Copilot (.github/skills + .github/instructions)
  npx ${SKILL_NAME} install -g                    # all repos of this user, Copilot (~/.copilot/skills)
  npx ${SKILL_NAME} install -a claude             # this repo, Claude Code
  npx ${SKILL_NAME} install -d ./tools/ai/skills  # a company tool with its own skills folder
`;

function parseArgs(argv) {
  const opts = { command: null, agents: [], global: false, project: process.cwd(), dir: null, force: false };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    const next = () => {
      const v = argv[++i];
      if (v === undefined || v.startsWith('-')) fail(`${a} needs a value`);
      return v;
    };
    if (a === '-h' || a === '--help') opts.command = 'help';
    else if (a === '-v' || a === '--version') opts.command = 'version';
    else if (a === '-a' || a === '--agent') opts.agents.push(...next().split(','));
    else if (a.startsWith('--agent=')) opts.agents.push(...a.slice(8).split(','));
    else if (a === '-g' || a === '--global') opts.global = true;
    else if (a === '-p' || a === '--project') opts.project = path.resolve(next());
    else if (a === '-d' || a === '--dir') opts.dir = path.resolve(next());
    else if (a === '-f' || a === '--force') opts.force = true;
    else if (!a.startsWith('-') && !opts.command) opts.command = a;
    else fail(`unknown argument: ${a}`);
  }
  opts.agents = opts.agents.map((s) => s.trim().toLowerCase()).filter(Boolean);
  if (opts.agents.includes('all')) opts.agents = Object.keys(AGENTS);
  for (const name of opts.agents) if (!AGENTS[name]) fail(`unknown agent "${name}". Known: ${Object.keys(AGENTS).join(', ')}, all`);
  return opts;
}

function fail(message) {
  console.error(`error: ${message}\nRun "npx ${SKILL_NAME} --help".`);
  process.exit(1);
}

const home = (p) => (p.startsWith('~/') ? path.join(os.homedir(), p.slice(2)) : p);

function defaultAgents() {
  return ['copilot'];
}

// [{ label, dir }] where dir is the skills folder (the skill itself goes to dir/SKILL_NAME)
function targets(opts) {
  if (opts.dir) return [{ label: 'custom folder', dir: opts.dir }];
  const names = opts.agents.length ? opts.agents : defaultAgents();
  const seen = new Set();
  return names
    .map((name) => {
      const agent = AGENTS[name];
      const dir = opts.global ? home(agent.global) : path.join(opts.project, agent.project);
      return { label: `${agent.label}`, name, dir };
    })
    .filter((t) => !seen.has(t.dir) && seen.add(t.dir));
}

function isOurSkill(dir) {
  const file = path.join(dir, 'SKILL.md');
  if (!fs.existsSync(file)) return false;
  return /^name:\s*figma-compose-tdd\s*$/m.test(fs.readFileSync(file, 'utf8'));
}

function installedVersion(dir) {
  const file = path.join(dir, 'SKILL.md');
  if (!fs.existsSync(file)) return null;
  const m = fs.readFileSync(file, 'utf8').match(/figma-compose-tdd v(\S+) -->/);
  return m ? m[1] : '?';
}

function copySkill(dest) {
  fs.cpSync(SKILL_SRC, dest, {
    recursive: true,
    filter: (src) => !/__pycache__|\.pyc$/.test(src),
  });
  // Make the scripts runnable on macOS/Linux.
  const scripts = path.join(dest, 'scripts');
  for (const f of fs.readdirSync(scripts)) {
    if (/\.(sh|py)$/.test(f)) fs.chmodSync(path.join(scripts, f), 0o755);
  }
}

function install(opts) {
  let done = 0;
  let first = null;
  for (const t of targets(opts)) {
    const dest = path.join(t.dir, SKILL_NAME);
    if (fs.existsSync(dest)) {
      if (!isOurSkill(dest)) {
        console.log(`skip     ${dest}: a different skill with this name is there; not touched`);
        continue;
      }
      if (!opts.force) {
        console.log(`skip     ${dest}: already installed (v${installedVersion(dest)}); use --force to replace with v${PKG.version}`);
        continue;
      }
      fs.rmSync(dest, { recursive: true, force: true });
    }
    fs.mkdirSync(t.dir, { recursive: true });
    copySkill(dest);
    console.log(`install  ${dest}  (${t.label})`);
    if (t.name === 'copilot' && !opts.global) installInstructions(opts);
    first = first || dest;
    done++;
  }
  if (done) {
    console.log(`
Installed ${SKILL_NAME} v${PKG.version}. Next:
  1. pip install -r ${path.relative(process.cwd(), path.join(first, 'engine', 'requirements.txt'))} Pillow
     python ${path.relative(process.cwd(), path.join(first, 'scripts', 'doctor.py'))}
  2. Connect the Figma MCP server to your agent (recommended).
  3. Ask your agent: "Implement this Figma design test-first: <figma URL>"
     In Copilot Chat (Agent mode) or Copilot CLI you can also type: /${SKILL_NAME} <figma URL>`);
  }
}

function installInstructions(opts) {
  const dest = path.join(opts.project, INSTRUCTIONS_DEST);
  if (fs.existsSync(dest) && !fs.readFileSync(dest, 'utf8').includes('installed by figma-compose-tdd')) {
    console.log(`skip     ${dest}: a different file is there; not touched`);
    return;
  }
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.copyFileSync(COPILOT_INSTRUCTIONS, dest);
  console.log(`install  ${dest}  (Copilot instructions: keep locked tests unchanged)`);
}

function uninstall(opts) {
  if (!opts.global && (opts.dir === null) && targets(opts).some((t) => t.name === 'copilot')) {
    const file = path.join(opts.project, INSTRUCTIONS_DEST);
    if (fs.existsSync(file) && fs.readFileSync(file, 'utf8').includes('installed by figma-compose-tdd')) {
      fs.rmSync(file);
      console.log(`removed  ${file}`);
    }
  }
  for (const t of targets(opts)) {
    const dest = path.join(t.dir, SKILL_NAME);
    if (!fs.existsSync(dest)) continue;
    if (!isOurSkill(dest)) {
      console.log(`skip     ${dest}: not this skill; not touched`);
      continue;
    }
    fs.rmSync(dest, { recursive: true, force: true });
    console.log(`removed  ${dest}`);
  }
}

function list(opts) {
  console.log(`${SKILL_NAME} v${PKG.version}  (${opts.global ? 'user folders' : `project ${opts.project}`})\n`);
  for (const [name, agent] of Object.entries(AGENTS)) {
    const dir = opts.global ? home(agent.global) : path.join(opts.project, agent.project);
    const dest = path.join(dir, SKILL_NAME);
    const state = isOurSkill(dest) ? `installed v${installedVersion(dest)}` : '-';
    console.log(`${name.padEnd(9)} ${path.join(dir, SKILL_NAME).padEnd(60)} ${state}\n          ${agent.label}`);
  }
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  switch (opts.command) {
    case 'install': return install(opts);
    case 'uninstall': return uninstall(opts);
    case 'list': return list(opts);
    case 'path': return console.log(SKILL_SRC);
    case 'version': return console.log(PKG.version);
    case 'help': case null: return console.log(HELP);
    default: return fail(`unknown command "${opts.command}"`);
  }
}

main();
