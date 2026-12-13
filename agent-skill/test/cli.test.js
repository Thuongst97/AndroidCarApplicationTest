// Smoke tests: CLI install/list/uninstall, scaffold + test-lock round trip, ui-diff. Run: npm test
'use strict';
const assert = require('assert');
const { execFileSync, spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const CLI = path.join(__dirname, '..', 'bin', 'cli.js');
const run = (args, cwd) => execFileSync(process.execPath, [CLI, ...args], { cwd, encoding: 'utf8' });
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'fct-'));
const py = process.env.PYTHON || 'python3';

// install: default = GitHub Copilot (.github/skills + .github/instructions)
let out = run(['install'], tmp);
const copilotSkill = path.join(tmp, '.github/skills/figma-compose-tdd');
assert.ok(fs.existsSync(path.join(copilotSkill, 'SKILL.md')), 'SKILL.md in .github/skills');
assert.ok(fs.existsSync(path.join(copilotSkill, 'engine/ComposeRobot/parser.py')), 'engine bundled');
assert.ok(!fs.existsSync(path.join(copilotSkill, 'engine/ComposeRobot/__pycache__')), 'no pycache');
const instr = path.join(tmp, '.github/instructions/figma-compose-tdd-locked-tests.instructions.md');
assert.match(fs.readFileSync(instr, 'utf8'), /applyTo:/);
assert.ok(!fs.existsSync(path.join(tmp, '.claude')) && !fs.existsSync(path.join(tmp, '.agents')), 'only Copilot by default (no duplicates)');
assert.match(run(['install'], tmp), /already installed \(v1/);
assert.match(run(['list'], tmp), /copilot .*installed v1/);
run(['install', '-a', 'claude,cursor'], tmp);
assert.ok(fs.existsSync(path.join(tmp, '.claude/skills/figma-compose-tdd/SKILL.md')));
assert.ok(fs.existsSync(path.join(tmp, '.cursor/skills/figma-compose-tdd/SKILL.md')));
// personal install goes to ~/.copilot/skills
const fakeHome = path.join(tmp, 'home');
execFileSync(process.execPath, [CLI, 'install', '-g'], { cwd: tmp, env: { ...process.env, HOME: fakeHome, USERPROFILE: fakeHome } });
assert.ok(fs.existsSync(path.join(fakeHome, '.copilot/skills/figma-compose-tdd/SKILL.md')));
const custom = path.join(tmp, 'company-skills');
run(['install', '--dir', custom], tmp);
assert.ok(fs.existsSync(path.join(custom, 'figma-compose-tdd', 'SKILL.md')));
// does not touch a foreign skill with the same name
const foreign = path.join(tmp, '.agents/skills/figma-compose-tdd');
fs.mkdirSync(foreign, { recursive: true });
fs.writeFileSync(path.join(foreign, 'SKILL.md'), '---\nname: other\n---\n');
assert.match(run(['install', '-a', 'agents', '--force'], tmp), /different skill/);
run(['uninstall', '-a', 'all'], tmp);
assert.ok(!fs.existsSync(copilotSkill) && !fs.existsSync(instr), 'uninstalled with instructions');
assert.ok(fs.existsSync(path.join(foreign, 'SKILL.md')), 'foreign skill kept');
assert.throws(() => run(['install', '-a', 'nope'], tmp));

// SKILL.md follows the Copilot / Agent Skills frontmatter
const md = fs.readFileSync(path.join(__dirname, '..', 'skill', 'figma-compose-tdd', 'SKILL.md'), 'utf8');
const fm = md.match(/^---\n([\s\S]*?)\n---\n/)[1];
const keys = fm.split('\n').filter((l) => /^[a-z-]+:/.test(l)).map((l) => l.split(':')[0]);
assert.deepStrictEqual(keys.filter((k) => !['name', 'description', 'argument-hint', 'license'].includes(k)), [], 'only Copilot-supported keys');
assert.match(fm, /^name: figma-compose-tdd$/m);
assert.ok(fm.match(/^description: (.*)$/m)[1].length <= 1024);

// scaffold + lock round trip in a fake project
const skill = path.join(__dirname, '..', 'skill', 'figma-compose-tdd');
const proj = path.join(tmp, 'proj');
fs.mkdirSync(path.join(proj, 'app'), { recursive: true });
const pyRun = (script, args) => spawnSync(py, [path.join(skill, 'scripts', script), ...args], { cwd: proj, encoding: 'utf8' });
let r = pyRun('scaffold.py', ['--module', 'app', '--package', 'com.example.shop', '--app', 'Shop', '--screen', 'Home', '--screen', 'Cart', '--min-touch', '48']);
assert.strictEqual(r.status, 0, r.stderr);
const t = path.join(proj, 'app/src/androidTest/java/com/example/shop');
for (const f of ['testing/AppComposeRule.kt', 'ShopTestSupport.kt', 'robots/HomeRobot.kt', 'CartTest.kt', 'ScreenContractTests.kt']) {
  const text = fs.readFileSync(path.join(t, f), 'utf8');
  assert.ok(!/__[A-Za-z_]+__/.test(text.replace(/__pycache__/g, '')), `placeholder left in ${f}`);
}
assert.match(fs.readFileSync(path.join(t, 'ScreenContractTests.kt'), 'utf8'), /class CartScreenContractTest : ShopScreenContract/);
assert.match(fs.readFileSync(path.join(proj, 'app/src/main/java/com/example/shop/ui/TestTags.kt'), 'utf8'), /HOME_SCREEN = "home_screen"/);
assert.match(fs.readFileSync(path.join(proj, 'app/atr.yml'), 'utf8'), /appPackage: com.example.shop/);
assert.ok(fs.existsSync(path.join(proj, 'robot-tests-app/app.compose')));
assert.ok(fs.existsSync(path.join(proj, 'doc/shop/UX_SPEC.md')));
assert.match(pyRun('scaffold.py', ['--module', 'app', '--package', 'com.example.shop', '--app', 'Shop']).stdout, /skip/);

r = pyRun('test-lock.py', ['check', '--module', 'app', '--root', proj]);
assert.notStrictEqual(r.status, 0, 'check without lock fails');
r = pyRun('test-lock.py', ['lock', '--module', 'app', '--root', proj]);
assert.notStrictEqual(r.status, 0, 'lock needs --approved-by');
r = pyRun('test-lock.py', ['lock', '--module', 'app', '--root', proj, '--approved-by', 'Reviewer']);
assert.strictEqual(r.status, 0, r.stderr);
r = pyRun('test-lock.py', ['check', '--module', 'app', '--root', proj]);
assert.strictEqual(r.status, 0, r.stdout + r.stderr);
fs.appendFileSync(path.join(t, 'CartTest.kt'), '\n// edited\n');
r = pyRun('test-lock.py', ['check', '--module', 'app', '--root', proj]);
assert.strictEqual(r.status, 1);
assert.match(r.stdout, /changed .*CartTest.kt/);

// ui-diff: identical images pass, different fail (needs Pillow)
if (spawnSync(py, ['-c', 'import PIL']).status === 0) {
  const mk = (file, color) => spawnSync(py, ['-c', `from PIL import Image; Image.new('RGB',(80,48),${color}).save(r'${file}')`]);
  for (const d of ['ref', 'same', 'other']) fs.mkdirSync(path.join(proj, d));
  mk(path.join(proj, 'ref/01-home.png'), '(10,10,10)');
  mk(path.join(proj, 'same/01-home.png'), '(12,12,12)');
  mk(path.join(proj, 'other/01-home.png'), '(200,10,10)');
  assert.strictEqual(pyRun('ui-diff.py', ['--actual', 'same', '--reference', 'ref', '--out', 'd1']).status, 0);
  assert.strictEqual(pyRun('ui-diff.py', ['--actual', 'other', '--reference', 'ref', '--out', 'd2']).status, 1);
} else {
  console.log('skip ui-diff test (no Pillow)');
}

fs.rmSync(tmp, { recursive: true, force: true });
console.log('all tests passed');

// SKILL.md version must match package.json
const skillMd = fs.readFileSync(path.join(__dirname, '..', 'skill', 'figma-compose-tdd', 'SKILL.md'), 'utf8');
assert.strictEqual(skillMd.match(/figma-compose-tdd v(\S+) -->/)[1], require('../package.json').version, 'bump the version comment in SKILL.md too');
